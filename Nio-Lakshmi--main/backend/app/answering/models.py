from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.llm import LLMUsage
from app.understanding.models import LanguageStyle

AnswerStatus = Literal["answered", "partial", "not_found", "conflict"]


class EvidenceFAQ(BaseModel):
    """One retrieved FAQ record, exactly as stored (never rewritten)."""

    model_config = ConfigDict(frozen=True)

    faq_id: str
    question: str
    answer: str

    @classmethod
    def from_candidate(cls, candidate) -> "EvidenceFAQ":
        """Build from a retrieval candidate (FusedCandidate, SemanticCandidate, KeywordCandidate or FAQRecord)."""
        question = getattr(candidate, "question", None) or getattr(candidate, "query")
        return cls(faq_id=candidate.faq_id, question=question, answer=candidate.answer)


class ModelAnswer(BaseModel):
    """The JSON the model must return."""

    model_config = ConfigDict(extra="forbid")

    status: AnswerStatus = Field(description="answered | partial | not_found | conflict")
    answer: str = Field(description="The answer in the requested language; empty string for not_found and conflict.")
    used_faq_ids: list[str] = Field(description="IDs of the evidence items the answer is based on.")


class GroundedAnswer(BaseModel):
    """Validated result of answer generation."""

    status: AnswerStatus
    answer: str                      # model text for answered/partial; configured fallback/conflict text otherwise
    faq_ids: list[str]               # FAQs the answer is based on (conflict: the conflicting FAQs; not_found: empty)
    language: LanguageStyle          # language the answer was requested in
    used_fallback_text: bool         # True when `answer` is a predefined message, not model text
    llm_called: bool                 # False when there was no evidence and no model call was made
    model: str | None = None
    usage: LLMUsage | None = None
