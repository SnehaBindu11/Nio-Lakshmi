"""Provider-neutral LLM interface and errors.

Everything outside app/llm/gemini_client.py depends only on this module, so replacing the Gemini
Interactions API with another call style (for example generateContent) is a one-file change.

Error messages here never contain prompts, answers, API keys or provider payloads. Provider text is kept in
`provider_message` for server-side logging only and must not be returned to end users.
"""
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict


class LLMError(Exception):
    """Base class for all LLM failures."""


class LLMConfigurationError(LLMError):
    """Missing or invalid configuration (API key, model id)."""


class LLMTimeoutError(LLMError):
    """The provider did not answer within the configured timeout."""


class LLMProviderError(LLMError):
    """The provider rejected or failed the request."""

    def __init__(self, kind: str, message: str, http_status: int | None = None, provider_message: str = "") -> None:
        super().__init__(message)
        self.kind = kind  # rate_limit | quota | auth | bad_request | not_found | server | connection | unknown
        self.http_status = http_status
        self.provider_message = provider_message

    @property
    def retryable(self) -> bool:
        return self.kind in {"rate_limit", "server", "connection"}


class LLMInvalidResponseError(LLMError):
    """The provider answered, but not with a usable result (empty, unfinished, not valid JSON, wrong schema)."""


class LLMModelMismatchError(LLMError):
    """The provider reports a different model than the one requested (possible silent model switch)."""


class LLMUsage(BaseModel):
    input_tokens: int = 0
    output_tokens: int = 0
    thought_tokens: int = 0


class LLMRequest(BaseModel):
    model_config = ConfigDict(frozen=True)

    model: str
    system_instruction: str
    input_text: str
    json_schema: dict | None = None  # when set, the response must be JSON conforming to this schema
    thinking_level: Literal["minimal", "low", "medium", "high"] | None = None


class LLMResponse(BaseModel):
    text: str
    model: str  # model reported by the provider
    usage: LLMUsage


class LLMClient(Protocol):
    async def generate(self, request: LLMRequest) -> LLMResponse: ...
