"""Code-side validation of the model's structured output (never trust model output blindly)."""
import re

from app.understanding.language import ascii_digits
from app.understanding.models import ModelOutput

MAX_NORMALIZED_LENGTH = 500
MAX_ENTITIES = 20
MAX_ENTITY_LENGTH = 120
MAX_CLARIFICATION_LENGTH = 300

_NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
_ORDINAL_NUMBER = re.compile(r"\d+\s*(?:st|nd|rd|th)\b", re.IGNORECASE)
_MODEL_CODE = re.compile(r"\b[A-Za-z][A-Za-z0-9]*(?:[-_/][A-Za-z0-9]+)+\b|\b[A-Za-z]+\d+[A-Za-z0-9]*\b")


class OutputProblem(ValueError):
    """The model output violates a rule. The message is safe to log (it contains no user text)."""


def extract_numbers(text: str) -> set[str]:
    """Numbers in text with thousands separators removed ('1,50,000' -> '150000'), any digit script."""
    text = _ORDINAL_NUMBER.sub(" ", ascii_digits(text))  # '2nd' is a reference, not data to preserve
    return {m.replace(",", "") for m in _NUMBER.findall(text)}


_numbers = extract_numbers  # backwards-compatible alias


def _model_codes(text: str) -> set[str]:
    return {m.lower() for m in _MODEL_CODE.findall(text) if any(c.isdigit() for c in m)}


def validate_output(output: ModelOutput, message: str) -> None:
    """Raise OutputProblem if the output is unusable or drops information that must be preserved."""
    normalized = output.normalized_query.strip()
    if not normalized:
        raise OutputProblem("normalized_query is empty")
    if len(normalized) > MAX_NORMALIZED_LENGTH:
        raise OutputProblem("normalized_query is too long")
    if len(output.entities) > MAX_ENTITIES or any(not e.strip() or len(e) > MAX_ENTITY_LENGTH for e in output.entities):
        raise OutputProblem("entities are malformed")
    if len(output.clarification_question) > MAX_CLARIFICATION_LENGTH:
        raise OutputProblem("clarification_question is too long")
    if output.needs_clarification and not output.clarification_question.strip():
        raise OutputProblem("needs_clarification is true but no clarification question was given")

    wanted_numbers = extract_numbers(message)
    missing_numbers = wanted_numbers - extract_numbers(normalized)
    if missing_numbers:
        raise OutputProblem(f"{len(missing_numbers)} number(s) from the user message are missing in normalized_query")

    normalized_lower = ascii_digits(normalized).lower()
    missing_codes = [c for c in _model_codes(ascii_digits(message)) if c not in normalized_lower]
    if missing_codes:
        raise OutputProblem(f"{len(missing_codes)} model number/identifier(s) from the user message are missing in normalized_query")
