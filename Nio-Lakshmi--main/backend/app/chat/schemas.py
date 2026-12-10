import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
HARD_MESSAGE_CAP = 10_000  # absolute parser limit; the configurable MAX_MESSAGE_LENGTH is enforced by the route

ChatStatus = Literal["answered", "partial", "fallback", "conflict", "clarification", "smalltalk"]


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_id: str | None = Field(default=None, description="Omit to start a new conversation; send the returned id to continue it.")
    message: str = Field(min_length=1, max_length=HARD_MESSAGE_CAP)

    @field_validator("message")
    @classmethod
    def _clean_message(cls, value: str) -> str:
        if _CONTROL.search(value):
            raise ValueError("The message contains control characters.")
        if not value.strip():
            raise ValueError("The message is empty.")
        return value


class ChatResponse(BaseModel):
    session_id: str
    answer: str
    detected_language: str
    status: ChatStatus = Field(description="answered | partial | fallback (no confirmed answer) | conflict | clarification | smalltalk (a greeting or thanks)")
    faq_ids: list[str] = Field(default_factory=list)
    session_expired: bool = Field(default=False, description="True if the id you sent had expired and a new conversation was started.")


class ResetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_id: str | None = None


class ResetResponse(BaseModel):
    status: Literal["reset"] = "reset"
    session_id: str = Field(description="The NEW session id to use from now on; the old conversation is cleared.")
    previous_session_found: bool
