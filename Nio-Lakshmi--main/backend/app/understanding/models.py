from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.llm import LLMUsage

# "Telugu" / "Hindi" mean the native script; "Tenglish" / "Hinglish" mean Telugu / Hindi written in English letters.
LanguageStyle = Literal["English", "Telugu", "Hindi", "Tenglish", "Hinglish", "Mixed", "Other"]


class ConversationTurn(BaseModel):
    """One completed user/assistant exchange, as supplied by the session memory (Phase 7)."""

    user: str
    assistant: str
    faq_ids: list[str] = Field(default_factory=list)
    entities: list[str] = Field(default_factory=list)


class ModelOutput(BaseModel):
    """The JSON the model must return. original_query is deliberately absent: code sets it from the real input."""

    model_config = ConfigDict(extra="forbid")

    detected_language: LanguageStyle = Field(description="Language and writing style of the user's message.")
    normalized_query: str = Field(description="Standalone English question suitable for FAQ retrieval.")
    entities: list[str] = Field(description="Product names, model numbers, identifiers, prices, measurements, exactly as written.")
    response_language: LanguageStyle = Field(description="Language the final answer must use.")
    language_requested_explicitly: bool = Field(description="True only if the user explicitly asked for a particular answer language.")
    needs_clarification: bool = Field(description="True if a reference in the message cannot be resolved confidently.")
    clarification_question: str = Field(description="Short question asking the user to clarify, in response_language; empty string if not needed.")


class QueryUnderstanding(BaseModel):
    """Validated result of the single query-understanding call for one user message."""

    original_query: str  # exactly what the user typed (never taken from the model)
    detected_language: LanguageStyle
    normalized_query: str
    entities: list[str]
    response_language: LanguageStyle
    language_requested_explicitly: bool
    needs_clarification: bool
    clarification_question: str | None
    corrections: list[str] = Field(default_factory=list, description="Deterministic code-side corrections applied to the model output.")
    model: str
    usage: LLMUsage
