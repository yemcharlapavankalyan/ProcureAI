import logging
from contextlib import asynccontextmanager
from time import monotonic

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.exc import TimeoutError as PoolTimeout
from starlette.exceptions import HTTPException

from . import (
    access,
    agent,
    documents,
    inventory,
    orders,
    proposals,
    reconciliation,
    supply,
)
from .config import Settings, load_settings
from .database import Database
from .document_ai import DocumentAI
from .language import Providers
from .limits import Restricted
from .observability import configure_logging, event, new_request_id, request_id
from .routes import ErrorDetail, ErrorResponse, health, v1
from .safeguards import BodyLimit

ERRORS = {
    400: ("BAD_REQUEST", "Malformed request"),
    429: ("TURN_LIMIT", "Conversation limit reached"),
    502: ("SPEECH_FAILED", "Speech unavailable"),
    401: ("UNAUTHORIZED", "Bearer credential required"),
    403: ("FORBIDDEN", "Permission denied"),
    409: ("CONFLICT", "Duplicate or conflicting record"),
    413: ("TOO_LARGE", "Upload too large"),
    415: ("INVALID_MEDIA", "Unsupported file"),
    404: ("NOT_FOUND", "Resource not found"),
    405: ("METHOD_NOT_ALLOWED", "Method not allowed"),
    422: ("INVALID_REQUEST", "Invalid request"),
    500: ("INTERNAL_ERROR", "Internal server error"),
    503: ("DATABASE_UNAVAILABLE", "Database unavailable"),
}


def error(status, headers=None):
    code, message = ERRORS.get(status, ("HTTP_ERROR", "Request failed"))
    body = ErrorResponse(
        error=ErrorDetail(code=code, message=message, request_id=request_id.get())
    )
    return JSONResponse(body.model_dump(), status_code=status, headers=headers)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app):
        app.state.settings = settings
        app.state.control = (
            Database(settings.model_copy(update={"postgres_pool_size": 3}))
            if settings.postgres_password
            else None
        )
        app.state.agent_factory = (
            (lambda: Providers(settings)) if settings.agent_enabled else None
        )
        app.state.extractor = (
            DocumentAI(settings) if settings.document_ai_enabled else None
        )
        if settings.demo_mode:
            from .judges import Offline

            app.state.agent_factory = Offline
            app.state.extractor = None
        app.state.db = Database(settings) if settings.postgres_password else None
        try:
            yield
        finally:
            if app.state.db:
                app.state.db.engine.dispose()
                app.state.control.engine.dispose()

    public_docs = settings.app_env != "production"
    app = FastAPI(
        title="ProcureAI",
        responses={"default": {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
        version="0.1.0",
        lifespan=lifespan,
        openapi_url="/openapi.json" if public_docs else None,
        redoc_url=None,
    )
    if settings.demo_mode:
        from .judges import router as demo_router

        app.include_router(demo_router)
    app.include_router(health)
    app.include_router(v1)
    app.include_router(access.router)
    app.include_router(inventory.router)
    app.include_router(supply.router)
    app.include_router(proposals.router)
    app.include_router(agent.router)
    app.include_router(orders.router)
    app.include_router(reconciliation.router)
    app.include_router(documents.router)

    @app.exception_handler(IntegrityError)
    async def conflict(request, exc):
        return error(409)

    @app.exception_handler(PoolTimeout)
    @app.exception_handler(OperationalError)
    async def unavailable(request, exc):
        return error(503)

    @app.exception_handler(Restricted)
    async def limited(request, exc):
        code = "RATE_LIMITED" if exc.status_code == 429 else "PROVIDER_DISABLED"
        message = (
            f"Limit reached for {exc.kind}. Retry after the indicated delay."
            if exc.status_code == 429
            else "Provider disabled. Use the manual workflow."
        )
        return JSONResponse(
            ErrorResponse(
                error=ErrorDetail(
                    code=code, message=message, request_id=request_id.get()
                )
            ).model_dump(),
            status_code=exc.status_code,
            headers=exc.headers,
        )

    @app.exception_handler(agent.AgentUnavailable)
    async def assistant_unavailable(request, exc):
        body = ErrorResponse(
            error=ErrorDetail(
                code="AGENT_UNAVAILABLE",
                message="Assistant unavailable. Use inventory or planning directly.",
                request_id=request_id.get(),
            )
        )
        return JSONResponse(body.model_dump(), status_code=503)

    @app.exception_handler(HTTPException)
    async def http_error(request, exc):
        return error(exc.status_code, exc.headers)

    @app.exception_handler(RequestValidationError)
    async def invalid(request, exc):
        return error(422)

    app.add_middleware(BodyLimit)

    @app.middleware("http")
    async def correlate(request: Request, call_next):
        token = request_id.set(new_request_id())
        start = monotonic()
        try:
            try:
                response = await call_next(request)
            except Exception:  # noqa: BLE001 - sanitize unexpected failures at the API boundary
                response = error(500)
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["Cache-Control"] = "no-store"
            response.headers["X-Request-ID"] = request_id.get()
            event(
                "request",
                logging.ERROR if response.status_code >= 500 else logging.INFO,
                route=getattr(request.scope.get("route"), "path", "unknown"),
                status=response.status_code,
                elapsed_ms=round((monotonic() - start) * 1000),
            )
            return response
        finally:
            request_id.reset(token)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        expose_headers=["Retry-After", "X-Request-ID"],
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
    )
    return app
