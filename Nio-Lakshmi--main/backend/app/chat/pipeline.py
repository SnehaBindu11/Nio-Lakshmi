"""The complete question-to-answer pipeline (PROJECT_SPEC section 6, steps 1-11)."""
import asyncio
import logging
import time
from dataclasses import dataclass, field
from typing import Protocol

from app.answering import AnswerService, FallbackMessages
from app.chat.relevance import RelevanceGate
from app.chat.schemas import ChatStatus
from app.chat.smalltalk import detect_smalltalk
from app.retrieval import HybridResult
from app.sessions import SessionManager
from app.understanding import QueryUnderstandingService
from app.understanding.language import script_counts

log = logging.getLogger("nio.chat")


class Retriever(Protocol):
    def retrieve(self, normalized_query: str) -> HybridResult: ...


class ChatPipelineError(Exception):
    """A step failed. Carries the original exception and the best-known user language for the friendly error text."""

    def __init__(self, cause: BaseException, language: str) -> None:
        super().__init__(type(cause).__name__)
        self.cause, self.language = cause, language


def guess_language(message: str) -> str:
    """Language for error texts when understanding has not run yet: script is reliable, Latin letters default to English."""
    tel, dev, total = script_counts(message)
    if total and tel / total >= 0.5:
        return "Telugu"
    if total and dev / total >= 0.5:
        return "Hindi"
    return "English"


@dataclass
class ChatOutcome:
    session_id: str
    answer: str
    detected_language: str
    status: ChatStatus
    faq_ids: list[str]
    session_expired: bool
    timings_ms: dict[str, int] = field(default_factory=dict)
    tokens: dict[str, int] = field(default_factory=dict)


class ChatPipeline:
    def __init__(
        self,
        *,
        sessions: SessionManager,
        understanding: QueryUnderstandingService,
        retriever: Retriever,
        gate: RelevanceGate,
        answers: AnswerService,
        fallbacks: FallbackMessages,
        max_evidence: int = 5,
    ) -> None:
        self.sessions, self.understanding, self.retriever = sessions, understanding, retriever
        self.gate, self.answers, self.fallbacks, self.max_evidence = gate, answers, fallbacks, max_evidence

    async def handle(self, message: str, session_id: str | None) -> ChatOutcome:
        """Raises InvalidSessionIdError for a malformed id and ChatPipelineError for any failed step. A failed message
        records nothing in the session."""
        info = self.sessions.resolve(session_id)           # 2. identify (or start) the session
        language = guess_language(message)
        smalltalk = detect_smalltalk(message)
        if smalltalk:                                       # a pure greeting or thanks: fixed reply, no model call, not remembered
            kind, small_language = smalltalk
            log.info("chat handled", extra={"status": "smalltalk", "language": small_language, "faq_count": 0, "new_session": info.created,
                                            "session_expired": info.expired_previous, "kind": kind})
            return ChatOutcome(info.session_id, self.fallbacks.get(kind, small_language), small_language, "smalltalk", [], info.expired_previous)
        timings: dict[str, int] = {}
        tokens = {"normalizer_in": 0, "normalizer_out": 0, "answer_in": 0, "answer_out": 0, "answer_thought": 0}
        t = time.monotonic()

        def lap(name: str) -> None:
            nonlocal t
            now = time.monotonic()
            timings[name] = int((now - t) * 1000)
            t = now

        try:
            async with self.sessions.session_lock(info.session_id):                 # one message at a time per session
                history = self.sessions.history(info.session_id)                    # 2. the sliding window
                understood = await self.understanding.understand(message, history)  # 3. one Flash-Lite call
                language = understood.response_language
                tokens["normalizer_in"], tokens["normalizer_out"] = understood.usage.input_tokens, understood.usage.output_tokens
                lap("understand")

                faq_ids: list[str] = []
                if understood.needs_clarification:                                  # unresolved reference: ask, do not guess
                    answer, status = understood.clarification_question or "", "clarification"
                else:
                    result = await asyncio.to_thread(self.retriever.retrieve, understood.normalized_query)   # 4-7
                    lap("retrieve")
                    evidence = self.gate.select(result, self.max_evidence)                                   # 8. relevance gate
                    if not evidence:
                        answer, status = self.fallbacks.get("fallback", language), "fallback"
                    else:
                        generated = await self.answers.answer(understood.original_query, language, evidence, history)   # 9
                        lap("answer")
                        answer, faq_ids = generated.answer, generated.faq_ids
                        status = {"answered": "answered", "partial": "partial", "conflict": "conflict", "not_found": "fallback"}[generated.status]
                        if generated.usage:
                            tokens["answer_in"], tokens["answer_out"], tokens["answer_thought"] = (
                                generated.usage.input_tokens, generated.usage.output_tokens, generated.usage.thought_tokens)
                self.sessions.record_turn(info.session_id, user=message, assistant=answer, faq_ids=faq_ids, entities=understood.entities)  # 10
        except Exception as exc:  # noqa: BLE001 - re-raised below with the user's language attached; never swallowed
            raise ChatPipelineError(exc, language) from exc

        outcome = ChatOutcome(info.session_id, answer, understood.detected_language, status, faq_ids, info.expired_previous, timings, tokens)  # 11
        log.info("chat handled", extra={"status": status, "language": understood.detected_language, "faq_count": len(faq_ids),
                                        "timings_ms": timings, "tokens": tokens, "new_session": info.created, "session_expired": info.expired_previous})
        return outcome
