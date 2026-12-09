"""ASGI middleware: request id + request log, and a hard request-body size limit."""
import json
import logging
import time
import uuid

from starlette.middleware.base import BaseHTTPMiddleware

from app.api.schemas import ErrorResponse
from app.api.user_messages import invalid_request_message
from app.logging_config import request_id_var

log = logging.getLogger("nio.http")


class RequestContextMiddleware(BaseHTTPMiddleware):
    """Gives every request a fresh id (never trusted from the client), logs metadata, returns it as X-Request-ID."""

    async def dispatch(self, request, call_next):
        request_id = uuid.uuid4().hex[:16]
        token = request_id_var.set(request_id)
        started = time.monotonic()
        try:
            response = await call_next(request)
            response.headers["X-Request-ID"] = request_id
            # path only: no query string, no body, no client address
            log.info("request", extra={"method": request.method, "path": request.url.path, "status": response.status_code,
                                       "duration_ms": int((time.monotonic() - started) * 1000)})
            return response
        finally:
            request_id_var.reset(token)


class _TooLarge(BaseException):
    """Derives from BaseException on purpose: FastAPI's body parsing catches Exception and would turn this signal into a
    generic 400, hiding the real reason (413)."""


class BodySizeLimitMiddleware:
    def __init__(self, app, max_bytes: int) -> None:
        self.app, self.max_bytes = app, max_bytes

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        for name, value in scope.get("headers", []):
            if name == b"content-length" and value.isdigit() and int(value) > self.max_bytes:
                await self._reject(send)
                return
        total, started = 0, False

        async def limited_receive():
            nonlocal total
            message = await receive()
            if message["type"] == "http.request":
                total += len(message.get("body", b""))
                if total > self.max_bytes:
                    raise _TooLarge
            return message

        async def tracking_send(message):
            nonlocal started
            started = started or message["type"] == "http.response.start"
            await send(message)

        try:
            await self.app(scope, limited_receive, tracking_send)
        except _TooLarge:
            if not started:
                await self._reject(send)

    async def _reject(self, send) -> None:
        body = ErrorResponse(error_code="request_too_large", message=invalid_request_message("English"), retryable=False).model_dump_json().encode()
        await send({"type": "http.response.start", "status": 413, "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]})
        await send({"type": "http.response.body", "body": body})
