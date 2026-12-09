from app.config import Settings
from app.sessions.maintenance import MultipleWorkersError, ensure_single_worker, run_cleanup_loop
from app.sessions.manager import InvalidSessionIdError, SessionError, SessionManager, SessionNotFoundError
from app.sessions.models import SessionInfo


def build_session_manager(settings: Settings) -> SessionManager:
    return SessionManager(
        max_turns=settings.max_conversation_turns,
        expiry_minutes=settings.session_expiry_minutes,
        max_sessions=settings.session_max_count,
    )


__all__ = [
    "InvalidSessionIdError", "MultipleWorkersError", "SessionError", "SessionInfo", "SessionManager",
    "SessionNotFoundError", "build_session_manager", "ensure_single_worker", "run_cleanup_loop",
]
