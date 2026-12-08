"""Safety net for live tests: refuse to send real company content to the provider (free-tier terms)."""
import json
import os
import re
from pathlib import Path

from dotenv import dotenv_values

from app.llm import LLMClient, LLMRequest, LLMResponse

SNAPSHOT = Path(__file__).resolve().parents[3] / "data" / "faq_snapshot.json"
BACKEND_ENV = Path(__file__).resolve().parents[2] / ".env"


def _forbidden_words() -> tuple[str, ...]:
    """Words that must never be sent (e.g. the company name). Kept in the UNTRACKED backend/.env so this public
    file does not contain them: LIVE_GUARD_FORBIDDEN_WORDS=word1,word2"""
    raw = os.environ.get("LIVE_GUARD_FORBIDDEN_WORDS") or (dotenv_values(BACKEND_ENV).get("LIVE_GUARD_FORBIDDEN_WORDS") if BACKEND_ENV.exists() else "") or ""
    return tuple(w.strip().lower() for w in raw.split(",") if w.strip())


FORBIDDEN_WORDS = _forbidden_words()
_norm = lambda s: " ".join(re.findall(r"\w+", s.lower()))  # noqa: E731


class RealContentBlocked(AssertionError):
    pass


def _faq_texts() -> list[str]:
    if not SNAPSHOT.exists():
        return []
    records = json.loads(SNAPSHOT.read_text(encoding="utf-8"))["records"]
    texts = [_norm(r["query"]) for r in records] + [_norm(r["answer"]) for r in records]
    return [t for t in texts if len(t.split()) >= 3]


class GuardedClient:
    """Wraps any LLMClient; raises BEFORE the request leaves the machine if it contains FAQ text or the company name."""

    def __init__(self, inner: LLMClient) -> None:
        self._inner, self._faq = inner, _faq_texts()
        self.sent = 0

    async def generate(self, request: LLMRequest) -> LLMResponse:
        outgoing = _norm(request.input_text + " " + request.system_instruction)
        padded = " " + outgoing + " "
        for word in FORBIDDEN_WORDS:
            if word and word in outgoing:
                raise RealContentBlocked(f"a forbidden word (company name) was found in an outgoing request")
        for t in self._faq:
            if " " + t + " " in padded:
                raise RealContentBlocked("real FAQ text found in an outgoing request")
        self.sent += 1
        return await self._inner.generate(request)
