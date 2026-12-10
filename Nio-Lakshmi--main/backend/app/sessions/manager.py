"""In-memory conversation sessions with a sliding window (spec section 8, Phase 7).

What is stored, where, until when:
- WHERE: only in the memory of this process. Never written to disk, never logged (logs contain a short hash of the id).
- WHAT: per session an unguessable id, activity timestamps and the last MAX_CONVERSATION_TURNS complete turns
  (user message, assistant reply, FAQ ids, entities).
- UNTIL: the session is deleted when it has been idle for SESSION_EXPIRY_MINUTES, when it is reset or ended, when it
  is evicted because SESSION_MAX_COUNT was reached (least recently active first), or when the process restarts.
Limits (accepted MVP limitations): sessions are lost on restart and are not shared between processes, so exactly one
backend worker must run. A previous assistant reply is conversation context only, never an independent source of facts.
"""
import asyncio
import hashlib
import logging
import re
import secrets
import threading
import time
from collections import deque
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import AsyncIterator, Callable, Sequence

from app.sessions.models import SessionInfo
from app.understanding.models import ConversationTurn

log = logging.getLogger("nio.sessions")

SESSION_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{20,64}$")
MAX_ENTITIES_PER_TURN = 10
MAX_FAQ_IDS_PER_TURN = 20
MAX_ITEM_LENGTH = 120


class SessionError(Exception):
    """Base class for session problems."""


class InvalidSessionIdError(SessionError, ValueError):
    """The session id has an invalid format (reject the request; do not look it up)."""


class SessionNotFoundError(SessionError):
    """No live session has this id (never existed, expired, ended, or lost in a restart)."""


@dataclass
class _Session:
    id: str
    created_at: float
    last_active: float
    turns: deque
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)


def _tag(session_id: str) -> str:
    return hashlib.sha256(session_id.encode()).hexdigest()[:8]  # the id itself is a credential: never log it


def _clean(items: Sequence[str], limit: int) -> list[str]:
    cleaned = [i.strip()[:MAX_ITEM_LENGTH] for i in items if isinstance(i, str) and i.strip()]
    return list(dict.fromkeys(cleaned))[:limit]


class SessionManager:
    def __init__(
        self,
        *,
        max_turns: int = 10,
        expiry_minutes: float = 30,
        max_sessions: int = 5000,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if max_turns < 1 or expiry_minutes <= 0 or max_sessions < 1:
            raise ValueError("max_turns, expiry_minutes and max_sessions must be positive.")
        self._max_turns, self._ttl, self._max_sessions, self._clock = max_turns, expiry_minutes * 60.0, max_sessions, clock
        self._sessions: dict[str, _Session] = {}
        self._mutex = threading.RLock()

    # ---------- internal ----------
    def _expired(self, s: _Session) -> bool:
        return self._clock() - s.last_active >= self._ttl

    def _live(self, session_id: str) -> _Session | None:
        """The live session for this id, or None. An expired session is deleted on the spot."""
        s = self._sessions.get(session_id)
        if s is None:
            return None
        if self._expired(s):
            del self._sessions[session_id]
            log.info("session expired id=%s", _tag(session_id))
            return None
        return s

    @staticmethod
    def _check_id(session_id: str) -> None:
        if not isinstance(session_id, str) or not SESSION_ID_PATTERN.fullmatch(session_id):
            raise InvalidSessionIdError("The session id is not valid.")

    def _create(self) -> _Session:
        if len(self._sessions) >= self._max_sessions:
            self._cleanup_locked()
        while len(self._sessions) >= self._max_sessions:       # still full: drop the least recently active session
            oldest = min(self._sessions.values(), key=lambda x: x.last_active)
            del self._sessions[oldest.id]
            log.warning("session evicted (capacity %d reached) id=%s", self._max_sessions, _tag(oldest.id))
        now = self._clock()
        session = _Session(id=secrets.token_urlsafe(24), created_at=now, last_active=now, turns=deque(maxlen=self._max_turns))
        self._sessions[session.id] = session
        log.info("session created id=%s", _tag(session.id))
        return session

    def _cleanup_locked(self) -> int:
        dead = [sid for sid, s in self._sessions.items() if self._expired(s)]
        for sid in dead:
            del self._sessions[sid]
        if dead:
            log.info("session cleanup removed %d expired session(s)", len(dead))
        return len(dead)

    # ---------- public API ----------
    def resolve(self, session_id: str | None) -> SessionInfo:
        """Return the live session for a chat request, or start a new one.

        - None: a new conversation, new server-generated id.
        - a live id: that session (activity refreshed).
        - an unknown/expired id: a NEW session with a NEW id and expired_previous=True. The server never adopts an id
          chosen by the client (that would allow session fixation and collisions between users).
        Raises InvalidSessionIdError for a malformed id.
        """
        if session_id is not None:
            self._check_id(session_id)
        with self._mutex:
            if session_id is not None:
                existing = self._live(session_id)
                if existing is not None:
                    existing.last_active = self._clock()
                    return SessionInfo(session_id=existing.id, created=False, expired_previous=False)
            fresh = self._create()
            return SessionInfo(session_id=fresh.id, created=True, expired_previous=session_id is not None)

    def history(self, session_id: str) -> list[ConversationTurn]:
        """The active context: at most `max_turns` most recent complete turns, oldest first (copies)."""
        self._check_id(session_id)
        with self._mutex:
            s = self._live(session_id)
            if s is None:
                raise SessionNotFoundError("No active session with this id.")
            return [t.model_copy(deep=True) for t in s.turns]

    def record_turn(self, session_id: str, *, user: str, assistant: str, faq_ids: Sequence[str] = (), entities: Sequence[str] = ()) -> None:
        """Append one COMPLETE turn (call only after the reply was produced). The oldest turn beyond the window is dropped."""
        self._check_id(session_id)
        if not user or not user.strip() or not assistant or not assistant.strip():
            raise ValueError("A turn needs both a user message and an assistant reply.")
        with self._mutex:
            s = self._live(session_id)
            if s is None:
                raise SessionNotFoundError("No active session with this id.")
            s.turns.append(ConversationTurn(user=user, assistant=assistant, faq_ids=_clean(faq_ids, MAX_FAQ_IDS_PER_TURN), entities=_clean(entities, MAX_ENTITIES_PER_TURN)))
            s.last_active = self._clock()

    def reset(self, session_id: str) -> bool:
        """Clear the conversation context but keep the session (and its id) alive. False if there is no live session."""
        self._check_id(session_id)
        with self._mutex:
            s = self._live(session_id)
            if s is None:
                return False
            s.turns.clear()
            s.last_active = self._clock()
            log.info("session reset id=%s", _tag(session_id))
            return True

    def end(self, session_id: str) -> bool:
        """Delete the session entirely. False if there was none."""
        self._check_id(session_id)
        with self._mutex:
            existed = self._live(session_id) is not None
            self._sessions.pop(session_id, None)
            if existed:
                log.info("session ended id=%s", _tag(session_id))
            return existed

    def cleanup_expired(self) -> int:
        """Delete all idle sessions; returns how many were removed."""
        with self._mutex:
            return self._cleanup_locked()

    def count(self) -> int:
        """Number of stored sessions (expired ones that were not yet cleaned up are included)."""
        with self._mutex:
            return len(self._sessions)

    @asynccontextmanager
    async def session_lock(self, session_id: str) -> AsyncIterator[None]:
        """Serialize processing of messages that belong to the SAME session (e.g. a double-sent message), so turns are
        recorded in order. Different sessions never block each other."""
        self._check_id(session_id)
        with self._mutex:
            s = self._live(session_id)
            if s is None:
                raise SessionNotFoundError("No active session with this id.")
            lock = s.lock
        async with lock:
            yield
