"""Code-side checks of the model's answer. The model proposes; this module verifies.

A grounded answer may only contain facts that are in the FAQ items it cites. Numbers, e-mail addresses and links in
the answer must therefore appear in the cited FAQ text (or in the user's own question). Numbers that appear only in
the conversation history do NOT count: a previous chatbot answer is context, not an independent source of truth.
"""
import re
from typing import Mapping

from app.answering.models import EvidenceFAQ, ModelAnswer
from app.understanding.language import ascii_digits, script_counts
from app.understanding.validation import extract_numbers

MAX_ANSWER_LENGTH = 2000
_LIST_MARKER = re.compile(r"(?m)^\s*(?:\d+[.)]|[-*•])\s+")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_URL = re.compile(r"(?:https?://|www\.)[^\s)>\]]+", re.IGNORECASE)
_SCRIPT_MAJORITY = 0.5
_LATIN_STYLE_MAX_NATIVE = 0.1


class AnswerProblem(ValueError):
    """The answer is unusable. `code` is a stable machine-readable reason; the text contains no user or FAQ content."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(f"{code}{': ' + detail if detail else ''}")
        self.code = code


def check_language(answer: str, language: str) -> None:
    tel, dev, total = script_counts(answer)
    if total == 0:
        raise AnswerProblem("wrong_language", "the answer contains no letters")
    if language == "Telugu":
        if tel / total < _SCRIPT_MAJORITY:
            raise AnswerProblem("wrong_language", "expected Telugu script")
    elif language == "Hindi":
        if dev / total < _SCRIPT_MAJORITY:
            raise AnswerProblem("wrong_language", "expected Devanagari script")
    elif (tel + dev) / total > _LATIN_STYLE_MAX_NATIVE:
        raise AnswerProblem("wrong_language", f"expected Latin letters for {language}")


def validate_answer(output: ModelAnswer, *, question: str, language: str, evidence: Mapping[str, EvidenceFAQ]) -> None:
    """Raise AnswerProblem if the output breaks a rule. `language` is the effective answer language."""
    ids = list(dict.fromkeys(output.used_faq_ids))
    unknown = [i for i in ids if i not in evidence]
    if unknown:
        raise AnswerProblem("unknown_faq_id", f"{len(unknown)} cited id(s) were not in the evidence")

    status = output.status
    if status in ("answered", "partial"):
        if not output.answer.strip():
            raise AnswerProblem("status_inconsistent", f"status '{status}' without an answer text")
        if not ids:
            raise AnswerProblem("status_inconsistent", f"status '{status}' without any cited FAQ")
    elif status == "conflict" and len(ids) < 2:
        raise AnswerProblem("status_inconsistent", "conflict needs at least two cited FAQs")
    if status not in ("answered", "partial"):
        return  # not_found / conflict: the model text is ignored and replaced by the configured message

    answer = output.answer.strip()
    if len(answer) > MAX_ANSWER_LENGTH:
        raise AnswerProblem("too_long")

    cited_text = " ".join(f"{evidence[i].question} {evidence[i].answer}" for i in ids)
    body = _LIST_MARKER.sub("", answer)
    allowed_numbers = extract_numbers(cited_text) | extract_numbers(question)
    invented = extract_numbers(body) - allowed_numbers
    if invented:
        raise AnswerProblem("ungrounded_number", f"{len(invented)} number(s) in the answer are not in the cited FAQs")

    allowed_lower = ascii_digits(cited_text + " " + question).lower()
    for pattern, label in ((_EMAIL, "e-mail address"), (_URL, "link")):
        found = {m.lower().rstrip(".,;") for m in pattern.findall(body)}
        if any(item not in allowed_lower for item in found):
            raise AnswerProblem("ungrounded_contact", f"the answer contains a {label} that is not in the cited FAQs")

    check_language(answer, language)
