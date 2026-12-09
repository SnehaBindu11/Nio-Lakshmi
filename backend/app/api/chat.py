"""Chat and session endpoints (PROJECT_SPEC section 9)."""
import logging

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from app.api.errors import to_error_response
from app.api.schemas import ErrorResponse
from app.api.user_messages import invalid_request_message, message_for, too_long_message
from app.chat import ChatPipelineError, ChatRequest, ChatResponse, ResetRequest, ResetResponse, guess_language
from app.sessions import InvalidSessionIdError, SessionNotFoundError

log = logging.getLogger("nio.api")
router = APIRouter(prefix="/api/v1", tags=["chat"])

_ERROR_RESPONSES = {422: {"model": ErrorResponse}, 429: {"model": ErrorResponse}, 502: {"model": ErrorResponse}, 503: {"model": ErrorResponse}, 504: {"model": ErrorResponse}}


def _error(status: int, code: str, message: str, retryable: bool, headers: dict[str, str] | None = None) -> JSONResponse:
    return JSONResponse(status_code=status, content=ErrorResponse(error_code=code, message=message, retryable=retryable).model_dump(), headers=headers)


def _rate_limited(request: Request, language: str = "English") -> JSONResponse | None:
    allowed, retry_after = request.app.state.limiter.check(request.client.host if request.client else "unknown")
    if allowed:
        return None
    return _error(429, "rate_limited", message_for("rate_limited", language), True, {"Retry-After": str(retry_after)})


@router.post("/chat", response_model=ChatResponse, responses=_ERROR_RESPONSES)
async def chat(body: ChatRequest, request: Request):
    """Answer one user message using the authorised FAQ. Creates a session when `session_id` is omitted."""
    limited = _rate_limited(request, guess_language(body.message))
    if limited:
        return limited
    settings, pipeline = request.app.state.settings, request.app.state.pipeline
    language = guess_language(body.message)
    if len(body.message) > settings.max_message_length:
        return _error(422, "message_too_long", too_long_message(settings.max_message_length, language), False)
    if pipeline is None:
        return _error(503, "service_unavailable", message_for("unavailable", language), False)
    try:
        outcome = await pipeline.handle(body.message, body.session_id)
    except InvalidSessionIdError:
        return _error(422, "invalid_session_id", invalid_request_message(language), False)
    except ChatPipelineError as failure:
        status, error, headers = to_error_response(failure.cause, failure.language)
        log.error("chat failed", extra={"error_code": error.error_code, "cause": type(failure.cause).__name__, "http_status": status,
                                        "provider_kind": getattr(failure.cause, "kind", None)})
        return JSONResponse(status_code=status, content=error.model_dump(), headers=headers)
    return ChatResponse(session_id=outcome.session_id, answer=outcome.answer, detected_language=outcome.detected_language,
                        status=outcome.status, faq_ids=outcome.faq_ids, session_expired=outcome.session_expired)


@router.post("/sessions/reset", response_model=ResetResponse, responses=_ERROR_RESPONSES)
async def reset_session(body: ResetRequest, request: Request):
    """Start a NEW conversation: the old session (if any) is deleted and a fresh session id is returned."""
    limited = _rate_limited(request)
    if limited:
        return limited
    pipeline = request.app.state.pipeline
    if pipeline is None:
        return _error(503, "service_unavailable", message_for("unavailable"), False)
    sessions, found = pipeline.sessions, False
    if body.session_id is not None:
        try:
            async with sessions.session_lock(body.session_id):       # wait for a message in flight, then delete
                found = sessions.end(body.session_id)
        except InvalidSessionIdError:
            return _error(422, "invalid_session_id", invalid_request_message(), False)
        except SessionNotFoundError:
            found = False
    fresh = sessions.resolve(None)
    return ResetResponse(session_id=fresh.session_id, previous_session_found=found)
