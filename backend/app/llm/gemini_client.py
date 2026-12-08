"""The ONLY module that talks to the Gemini SDK (google-genai 3.8.0, Interactions API).

Verified against the installed SDK and the official docs on 2026-12-08 (docs/GEMINI_VERIFICATION.md):
- Stateless calls (`store=False`): conversation memory lives in our backend, nothing is stored server-side.
- No `temperature`/`top_p`/`top_k`/`candidate_count` (deprecated or unsupported for the approved models).
- Retry policy is explicit (the SDK default is up to 5 requests); same model only, never a fallback model.
- Interactions errors come from a different class hierarchy than `google.genai.errors`; they are imported from
  the SDK's compat module below. That import path is private, which is why the SDK version is pinned.
"""
import asyncio
import logging
import re
import time

from google import genai
from google.genai import types
from google.genai._gaos.lib import compat_errors as sdk_errors

from app.llm.base import (
    LLMConfigurationError,
    LLMInvalidResponseError,
    LLMModelMismatchError,
    LLMProviderError,
    LLMRequest,
    LLMResponse,
    LLMTimeoutError,
    LLMUsage,
)

log = logging.getLogger("nio.llm")
_MAX_PROVIDER_MESSAGE = 300


class GeminiInteractionsClient:
    def __init__(
        self,
        api_key: str,
        *,
        timeout_seconds: float = 10.0,
        max_attempts: int = 2,
        deadline_seconds: float = 20.0,
        base_url: str | None = None,  # tests point this at a local server; production leaves it None
    ) -> None:
        if not api_key or not api_key.strip():
            raise LLMConfigurationError("GEMINI_API_KEY is not configured.")
        self._api_key = api_key.strip()
        self._timeout = timeout_seconds
        self._deadline = deadline_seconds  # hard limit for the WHOLE call, including retries and backoff
        options = types.HttpOptions(
            retry_options=types.HttpRetryOptions(attempts=max_attempts),
            **({"base_url": base_url} if base_url else {}),
        )
        self._client = genai.Client(api_key=self._api_key, http_options=options)

    def _scrub(self, text: str) -> str:
        return text.replace(self._api_key, "<key>")[:_MAX_PROVIDER_MESSAGE]

    async def generate(self, request: LLMRequest) -> LLMResponse:
        if not request.model:
            raise LLMConfigurationError("No Gemini model id is configured for this call.")
        kwargs: dict = {
            "model": request.model,
            "input": request.input_text,
            "system_instruction": request.system_instruction,
            "store": False,
            "timeout": self._timeout,
        }
        if request.thinking_level:
            kwargs["generation_config"] = {"thinking_level": request.thinking_level}
        if request.json_schema is not None:
            kwargs["response_format"] = {"type": "text", "mime_type": "application/json", "schema": request.json_schema}

        started = time.monotonic()
        try:
            # `timeout` limits each HTTP phase of each attempt, not the whole call: a live run showed single calls
            # lasting 53 s with timeout=15. The deadline below is the real upper bound users will wait.
            async with asyncio.timeout(self._deadline):
                interaction = await self._client.aio.interactions.create(**kwargs)
        except TimeoutError as exc:
            log.warning("gemini call exceeded the %.0fs deadline model=%s", self._deadline, request.model)
            raise LLMTimeoutError(f"The AI provider did not respond within {self._deadline:g} seconds.") from exc
        except sdk_errors.APITimeoutError as exc:
            log.warning("gemini call timed out model=%s after=%.1fs", request.model, time.monotonic() - started)
            raise LLMTimeoutError(f"The AI provider did not respond within {self._timeout:g} seconds.") from exc
        except sdk_errors.APIStatusError as exc:
            raise self._status_error(request.model, exc) from exc
        except sdk_errors.APIConnectionError as exc:
            log.warning("gemini connection error model=%s", request.model)
            raise LLMProviderError("connection", "Could not connect to the AI provider.", provider_message=self._scrub(str(exc))) from exc
        except sdk_errors.APIError as exc:
            log.warning("gemini error model=%s type=%s", request.model, type(exc).__name__)
            raise LLMProviderError("unknown", "The AI provider returned an error.", provider_message=self._scrub(str(exc))) from exc

        return self._parse(request, interaction, time.monotonic() - started)

    def _status_error(self, model: str, exc: sdk_errors.APIStatusError) -> LLMProviderError:
        status = getattr(exc, "status_code", None)
        text = self._scrub(str(exc))
        if status == 429 and re.search(r"per day|daily|quota", text, re.IGNORECASE):
            kind = "quota"  # e.g. "limit: 20 requests per day on Free Tier": retrying in seconds cannot help
        elif status == 429:
            kind = "rate_limit"
        elif status in (401, 403) or (status == 400 and "api key" in text.lower()):
            kind = "auth"  # Gemini reports an invalid key as HTTP 400 "API key not valid"
        elif status == 400:
            kind = "bad_request"
        elif status == 404:
            kind = "not_found"
        elif status is not None and status >= 500:
            kind = "server"
        else:
            kind = "unknown"
        (log.error if kind == "quota" else log.warning)("gemini status error model=%s status=%s kind=%s", model, status, kind)
        return LLMProviderError(kind, f"The AI provider rejected the request ({kind}, HTTP {status}).", http_status=status, provider_message=text)

    def _parse(self, request: LLMRequest, interaction, elapsed: float) -> LLMResponse:
        status = getattr(interaction, "status", None)
        if status != "completed":
            raise LLMInvalidResponseError(f"The AI provider did not complete the request (status: {status}).")
        text = getattr(interaction, "output_text", None)
        if not text or not text.strip():
            raise LLMInvalidResponseError("The AI provider returned an empty response.")
        served = getattr(interaction, "model", None)
        if served and served != request.model:
            raise LLMModelMismatchError(f"Requested model '{request.model}' but the provider served '{served}'.")
        usage = getattr(interaction, "usage", None)
        result = LLMResponse(
            text=text,
            model=served or request.model,
            usage=LLMUsage(
                input_tokens=getattr(usage, "total_input_tokens", 0) or 0,
                output_tokens=getattr(usage, "total_output_tokens", 0) or 0,
                thought_tokens=getattr(usage, "total_thought_tokens", 0) or 0,
            ),
        )
        # Metadata only: prompts and answers are never logged.
        log.info("gemini ok model=%s elapsed=%.2fs in=%d out=%d thought=%d", result.model, elapsed, result.usage.input_tokens, result.usage.output_tokens, result.usage.thought_tokens)
        return result
