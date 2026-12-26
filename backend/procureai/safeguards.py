"""Limit request buffering before FastAPI parses JSON, including chunked requests."""

from starlette.exceptions import HTTPException
from starlette.types import ASGIApp, Receive, Scope, Send

MAX_BODY = 256_000
UPLOAD_LIMITS = {
    "text/csv": 1_000_000,
    "audio/wav": 3_000_000,
    "application/pdf": 5_000_000,
}


class BodyLimit:
    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        media = (
            dict(scope["headers"])
            .get(b"content-type", b"")
            .decode("latin-1")
            .split(";")[0]
            .strip()
            .lower()
        )
        limit = UPLOAD_LIMITS.get(media, MAX_BODY)
        total = 0

        async def limited():
            nonlocal total
            message = await receive()
            if message["type"] == "http.request":
                total += len(message.get("body", b""))
                if total > limit:
                    raise HTTPException(413)
            return message

        return await self.app(scope, limited, send)
