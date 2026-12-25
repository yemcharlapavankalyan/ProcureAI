from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

health = APIRouter(prefix="/health", tags=["Health"])
v1 = APIRouter(prefix="/api/v1", tags=["API v1"])


class Health(BaseModel):
    status: Literal["live", "ready"]


class Info(BaseModel):
    name: str = "ProcureAI"
    api_version: str = "v1"


class ErrorDetail(BaseModel):
    code: str
    message: str
    request_id: str


class ErrorResponse(BaseModel):
    error: ErrorDetail


@health.get("/live")
def live() -> Health:
    return Health(status="live")


@health.get("/ready", responses={503: {"model": ErrorResponse}})
def ready(request: Request) -> Health:
    db = request.app.state.db
    if db is None or not db.ready():
        raise HTTPException(503)
    return Health(status="ready")


@v1.get("/info")
def info() -> Info:
    return Info()
