"""Query understanding: exactly ONE model call per incoming user message (spec step 3)."""
import json
import logging
from typing import Sequence

from pydantic import ValidationError

from app.llm import LLMClient, LLMConfigurationError, LLMInvalidResponseError, LLMRequest
from app.understanding.language import correct_language
from app.understanding.models import ConversationTurn, ModelOutput, QueryUnderstanding
from app.understanding.references import clarification_text, ordinal_referent_problem
from app.understanding.prompts import SYSTEM_INSTRUCTION, build_input
from app.understanding.validation import OutputProblem, validate_output

log = logging.getLogger("nio.understanding")


class InvalidUnderstandingError(LLMInvalidResponseError):
    """The model answered, but its output is not usable. `reason` is safe to log (no user text)."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"The query-understanding output was not usable: {reason}")
        self.reason = reason


class QueryUnderstandingService:
    def __init__(
        self,
        client: LLMClient,
        *,
        model: str,
        thinking_level: str = "minimal",
        max_turns: int = 10,
        max_message_length: int = 1000,
    ) -> None:
        if not model:
            raise LLMConfigurationError("GEMINI_NORMALIZER_MODEL is not configured.")
        self._client, self._model, self._thinking = client, model, thinking_level
        self._max_turns, self._max_length = max_turns, max_message_length
        self._schema = ModelOutput.model_json_schema()

    async def understand(self, message: str, history: Sequence[ConversationTurn] = ()) -> QueryUnderstanding:
        """Detect language, normalize to a standalone English query, resolve references, extract entities."""
        if message is None or not message.strip():
            raise ValueError("The message must not be empty.")
        if len(message) > self._max_length:
            raise ValueError(f"The message is longer than {self._max_length} characters.")

        recent = list(history)[-self._max_turns :]  # sliding window: only the most recent complete turns
        response = await self._client.generate(
            LLMRequest(
                model=self._model,
                system_instruction=SYSTEM_INSTRUCTION,
                input_text=build_input(message, recent),
                json_schema=self._schema,
                thinking_level=self._thinking,
            )
        )
        try:
            output = ModelOutput.model_validate_json(response.text)
        except (ValidationError, json.JSONDecodeError, ValueError) as exc:
            log.warning("understanding: output failed schema validation (%s)", type(exc).__name__)
            raise InvalidUnderstandingError("not valid JSON for the expected schema") from exc
        try:
            validate_output(output, message)
        except OutputProblem as exc:
            log.warning("understanding: output rejected: %s", exc)
            raise InvalidUnderstandingError(str(exc)) from exc

        corrections: list[str] = []
        detected, note = correct_language(message, output.detected_language)
        if note:
            corrections.append(note)
        response_language = output.response_language
        if not output.language_requested_explicitly and response_language != detected:
            corrections.append(f"response_language '{response_language}' -> '{detected}' (no explicit language request)")
            response_language = detected

        needs_clarification, clarification_question = output.needs_clarification, output.clarification_question.strip()
        problem = ordinal_referent_problem(message, recent, output)
        if problem:  # enforce "ordinals refer only to the most recent assistant reply"; only ever turns an answer into a question
            corrections.append(problem)
            needs_clarification, clarification_question = True, clarification_text(response_language)

        return QueryUnderstanding(
            original_query=message,  # never taken from the model
            detected_language=detected,
            normalized_query=output.normalized_query.strip(),
            entities=list(dict.fromkeys(e.strip() for e in output.entities)),
            response_language=response_language,
            language_requested_explicitly=output.language_requested_explicitly,
            needs_clarification=needs_clarification,
            clarification_question=clarification_question if needs_clarification else None,
            corrections=corrections,
            model=response.model,
            usage=response.usage,
        )
