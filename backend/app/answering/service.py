"""Grounded answer generation (spec step 9): ONE model call per answered message, only when evidence exists."""
import json
import logging
from typing import Sequence

from pydantic import ValidationError

from app.answering.fallback import FallbackMessages
from app.answering.models import EvidenceFAQ, GroundedAnswer, ModelAnswer
from app.answering.prompts import SYSTEM_INSTRUCTION, build_input
from app.answering.validation import AnswerProblem, validate_answer
from app.llm import LLMClient, LLMConfigurationError, LLMInvalidResponseError, LLMRequest
from app.understanding.models import ConversationTurn, LanguageStyle

log = logging.getLogger("nio.answering")
SUPPORTED_LANGUAGES = ("English", "Telugu", "Hindi", "Tenglish", "Hinglish")
ANSWER_THINKING_LEVELS = ("low", "medium", "high")  # gemini-3.8-flash does not support "minimal"


class PaidTierNotConfirmedError(LLMConfigurationError):
    """FAQ content must not be sent to Gemini until the owner confirms a paid billing tier."""


class InvalidAnswerError(LLMInvalidResponseError):
    """The model answered, but the reply failed validation. `reason` is a stable code, safe to log."""

    def __init__(self, reason: str, detail: str = "") -> None:
        super().__init__(f"The generated answer was not usable: {reason}{': ' + detail if detail else ''}")
        self.reason = reason


class AnswerService:
    def __init__(
        self,
        client: LLMClient,
        *,
        model: str,
        thinking_level: str = "low",
        fallbacks: FallbackMessages | None = None,
        faq_content_allowed: bool = False,
        max_evidence: int = 5,
        max_turns: int = 10,
    ) -> None:
        if not model:
            raise LLMConfigurationError("GEMINI_ANSWER_MODEL is not configured.")
        if thinking_level not in ANSWER_THINKING_LEVELS:
            raise LLMConfigurationError(f"Unsupported thinking level '{thinking_level}' for the answer model.")
        self._client, self._model, self._thinking = client, model, thinking_level
        self._fallbacks = fallbacks or FallbackMessages()
        self._allowed, self._max_evidence, self._max_turns = faq_content_allowed, max_evidence, max_turns

    async def answer(
        self,
        question: str,
        response_language: LanguageStyle,
        evidence: Sequence[EvidenceFAQ],
        history: Sequence[ConversationTurn] = (),
    ) -> GroundedAnswer:
        if not question or not question.strip():
            raise ValueError("The question must not be empty.")
        language = response_language if response_language in SUPPORTED_LANGUAGES else "English"

        # De-duplicate by FAQID (first occurrence wins) and keep only the best-ranked items.
        unique: dict[str, EvidenceFAQ] = {}
        for item in evidence:
            unique.setdefault(item.faq_id, item)
        items = list(unique.values())[: self._max_evidence]

        if not items:  # nothing retrieved: safe fallback, no model call, nothing sent anywhere
            return self._fixed("not_found", language, [], llm_called=False)
        if not self._allowed:
            raise PaidTierNotConfirmedError(
                "Sending FAQ content to Gemini is disabled until the owner confirms a paid billing tier "
                "(set GEMINI_PAID_TIER_CONFIRMED=true)."
            )

        schema = ModelAnswer.model_json_schema()
        schema["properties"]["used_faq_ids"]["items"] = {"type": "string", "enum": [i.faq_id for i in items]}  # no invented ids
        response = await self._client.generate(
            LLMRequest(
                model=self._model,
                system_instruction=SYSTEM_INSTRUCTION,
                input_text=build_input(question, language, items, list(history)[-self._max_turns :]),
                json_schema=schema,
                thinking_level=self._thinking,
            )
        )
        try:
            output = ModelAnswer.model_validate_json(response.text)
        except (ValidationError, json.JSONDecodeError, ValueError) as exc:
            log.warning("answering: output failed schema validation (%s)", type(exc).__name__)
            raise InvalidAnswerError("schema") from exc
        try:
            validate_answer(output, question=question, language=language, evidence=unique)
        except AnswerProblem as exc:
            log.warning("answering: output rejected: %s", exc.code)
            raise InvalidAnswerError(exc.code, str(exc).split(": ", 1)[-1] if ": " in str(exc) else "") from exc

        ids = list(dict.fromkeys(output.used_faq_ids))
        if output.status in ("answered", "partial"):
            return GroundedAnswer(
                status=output.status, answer=output.answer.strip(), faq_ids=ids, language=language,
                used_fallback_text=False, llm_called=True, model=response.model, usage=response.usage,
            )
        result = self._fixed(output.status, language, ids if output.status == "conflict" else [], llm_called=True)
        return result.model_copy(update={"model": response.model, "usage": response.usage})

    def _fixed(self, status: str, language: str, faq_ids: list[str], *, llm_called: bool) -> GroundedAnswer:
        kind = "conflict" if status == "conflict" else "fallback"
        return GroundedAnswer(
            status=status, answer=self._fallbacks.get(kind, language), faq_ids=faq_ids, language=language,
            used_fallback_text=True, llm_called=llm_called,
        )
