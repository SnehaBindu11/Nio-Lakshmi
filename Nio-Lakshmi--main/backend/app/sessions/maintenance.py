"""Background cleanup and the single-worker safety check."""
import asyncio
import logging
import os

from app.sessions.manager import SessionError, SessionManager

log = logging.getLogger("nio.sessions")


class MultipleWorkersError(SessionError):
    """More than one backend worker would each hold a separate, inconsistent session store."""


def ensure_single_worker(environ: dict[str, str] | None = None) -> None:
    """Refuse to start with several workers: process-local sessions would silently diverge between them.
    Detects WEB_CONCURRENCY (read by uvicorn/gunicorn); the run command must also not pass --workers > 1."""
    env = os.environ if environ is None else environ
    raw = (env.get("WEB_CONCURRENCY") or "").strip()
    if raw.isdigit() and int(raw) > 1:
        raise MultipleWorkersError(
            f"WEB_CONCURRENCY={raw}: in-memory sessions require exactly one backend worker. "
            "Set WEB_CONCURRENCY=1 (or unset it) and do not use --workers."
        )


async def run_cleanup_loop(manager: SessionManager, interval_seconds: float) -> None:
    """Periodically delete expired sessions until cancelled (start it as a task at application startup)."""
    while True:
        await asyncio.sleep(interval_seconds)
        try:
            manager.cleanup_expired()
        except Exception:  # noqa: BLE001 - the loop must survive; the failure is logged with its traceback
            log.exception("session cleanup failed")
