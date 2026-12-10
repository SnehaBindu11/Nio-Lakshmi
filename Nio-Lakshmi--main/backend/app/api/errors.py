"""Maps internal failures to friendly, safe API errors (and registers the global handlers).

Provider messages, prompts, keys and stack traces are logged on the server only and never returned.
The chat endpoint (Phase 8) calls `to_error_response(exc, language)` once the user's language is known;
the global handlers use English because no language is known for an unhandled failure.
"""
import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api.schemas import ErrorResponse
from app.api.user_messages import message_for
from app.retrieval import RetrievalError
from app.llm import (
    LLMConfigurationError, LLMError, LLMInvalidResponseError, LLMModelMismatchError, LLMProviderError, LLMTimeoutError,
)

log = logging.getLogger("nio.api")


def to_error_response(exc: BaseException, language: str = "English") -> tuple[int, ErrorResponse, dict[str, str]]:
    """Return (http_status, body, extra_headers) for an exception."""
    if isinstance(exc, LLMTimeoutError):
        return 504, ErrorResponse(error_code="ai_timeout", message=message_for("timeout", language), retryable=True), {}
    if isinstance(exc, LLMProviderError) and exc.kind == "quota":   # daily quota used up: retrying in seconds cannot help
        return 503, ErrorResponse(error_code="ai_quota_exceeded", message=message_for("quota", language), retryable=False), {}
    if isinstance(exc, LLMProviderError) and exc.kind == "rate_limit":
        return 429, ErrorResponse(error_code="ai_busy", message=message_for("busy", language), retryable=True), {"Retry-After": "10"}
    if isinstance(exc, LLMProviderError) and exc.retryable:  # server / connection problems
        return 503, ErrorResponse(error_code="ai_unavailable", message=message_for("unavailable", language), retryable=True), {"Retry-After": "30"}
    if isinstance(exc, (LLMInvalidResponseError, LLMModelMismatchError)):
        return 502, ErrorResponse(error_code="ai_invalid_response", message=message_for("invalid_response", language), retryable=True), {}
    if isinstance(exc, RetrievalError):  # indexes missing, inconsistent or unreadable: an operator problem, not the user's
        return 503, ErrorResponse(error_code="service_unavailable", message=message_for("unavailable", language), retryable=False), {}
    if isinstance(exc, (LLMProviderError, LLMConfigurationError, LLMError)):
        # auth / bad request / unknown model / missing configuration: our problem, not retryable by the user
        return 503, ErrorResponse(error_code="ai_unavailable", message=message_for("unavailable", language), retryable=False), {}
    return 500, ErrorResponse(error_code="internal_error", message=message_for("internal", language), retryable=True), {}


def _log(exc: BaseException) -> None:
    # Technical detail goes to the server log only. Provider text is already scrubbed of the key and truncated.
    if isinstance(exc, LLMProviderError):
        log.error("llm provider error kind=%s status=%s detail=%s", exc.kind, exc.http_status, exc.provider_message)
    elif isinstance(exc, (LLMError, RetrievalError)):
        log.error("llm error %s: %s", type(exc).__name__, exc)
    else:
        log.error("unhandled error %s", type(exc).__name__, exc_info=exc)


def register_error_handlers(app: FastAPI) -> None:
    def respond(exc: BaseException) -> JSONResponse:
        _log(exc)
        status, body, headers = to_error_response(exc)
        return JSONResponse(status_code=status, content=body.model_dump(), headers=headers)

    @app.exception_handler(LLMError)
    async def _llm_error(_: Request, exc: LLMError) -> JSONResponse:
        return respond(exc)

    @app.exception_handler(Exception)
    async def _unhandled(_: Request, exc: Exception) -> JSONResponse:
        return respond(exc)
