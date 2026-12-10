"""Tests the REAL google-genai SDK against a local fake server (no network, no real key)."""
import json
import logging
import socket

import pytest

from app.llm import (
    GeminiInteractionsClient, LLMConfigurationError, LLMInvalidResponseError, LLMModelMismatchError,
    LLMProviderError, LLMRequest, LLMTimeoutError,
)

pytestmark = pytest.mark.anyio
FAKE_KEY = "AIza-FAKE-KEY-for-tests-0123456789abcdef"
REQ = LLMRequest(model="gemini-3.5-flash-lite", system_instruction="Be brief.", input_text="Reply with: pong", thinking_level="minimal")


def client(server, attempts=2, timeout=5.0):
    return GeminiInteractionsClient(FAKE_KEY, timeout_seconds=timeout, max_attempts=attempts, base_url=server.url)


async def test_success_returns_text_model_and_usage(fake_gemini):
    r = await client(fake_gemini).generate(REQ)
    assert r.text == "pong" and r.model == "gemini-3.5-flash-lite"
    assert r.usage.input_tokens > 0 and r.usage.output_tokens >= 1 and r.usage.thought_tokens == 0
    assert len(fake_gemini.requests) == 1


async def test_request_body_follows_the_verified_api_contract(fake_gemini):
    schema = {"type": "object", "properties": {"a": {"type": "string"}}}
    await client(fake_gemini).generate(REQ.model_copy(update={"json_schema": schema}))
    body = fake_gemini.requests[0]
    assert body["model"] == "gemini-3.5-flash-lite" and body["store"] is False
    assert body["system_instruction"] == "Be brief." and body["input"] == "Reply with: pong"
    assert body["generation_config"] == {"thinking_level": "minimal"}
    assert body["response_format"] == {"type": "text", "mime_type": "application/json", "schema": schema}
    # parameters the docs say must NOT be sent to these models
    flat = json.dumps(body)
    for forbidden in ("temperature", "top_p", "top_k", "candidate_count", "previous_interaction_id"):
        assert forbidden not in flat


async def test_no_schema_and_no_thinking_level_are_omitted(fake_gemini):
    await client(fake_gemini).generate(LLMRequest(model="gemini-3.5-flash-lite", system_instruction="x", input_text="y"))
    body = fake_gemini.requests[0]
    assert "response_format" not in body and "generation_config" not in body


async def test_api_key_travels_in_a_header_never_in_the_body(fake_gemini):
    await client(fake_gemini).generate(REQ)
    assert FAKE_KEY not in json.dumps(fake_gemini.requests[0])
    assert fake_gemini.headers_seen[0].get("x-goog-api-key") == FAKE_KEY


# ---------------- failure mapping, with retry counts ----------------
@pytest.mark.parametrize("status,kind,hits", [(503, "server", 2), (429, "rate_limit", 2), (500, "server", 2)])
async def test_transient_errors_are_retried_exactly_once_with_the_same_model(fake_gemini, status, kind, hits):
    fake_gemini.mode = f"status:{status}"
    with pytest.raises(LLMProviderError) as e:
        await client(fake_gemini, attempts=2).generate(REQ)
    assert e.value.kind == kind and e.value.http_status == status and e.value.retryable
    assert len(fake_gemini.requests) == hits
    assert {r["model"] for r in fake_gemini.requests} == {"gemini-3.5-flash-lite"}  # never a fallback model


async def test_single_attempt_means_no_retry(fake_gemini):
    fake_gemini.mode = "status:503"
    with pytest.raises(LLMProviderError):
        await client(fake_gemini, attempts=1).generate(REQ)
    assert len(fake_gemini.requests) == 1


@pytest.mark.parametrize("status,kind", [(400, "bad_request"), (404, "not_found"), (401, "auth"), (403, "auth")])
async def test_permanent_errors_are_not_retried(fake_gemini, status, kind):
    fake_gemini.mode = f"status:{status}"
    with pytest.raises(LLMProviderError) as e:
        await client(fake_gemini, attempts=3).generate(REQ)
    assert e.value.kind == kind and not e.value.retryable
    assert len(fake_gemini.requests) == 1


async def test_invalid_key_reported_by_gemini_as_http_400_is_classified_as_auth(fake_gemini):
    fake_gemini.mode, fake_gemini.error_message = "status:400", "API key not valid. Please pass a valid API key."
    with pytest.raises(LLMProviderError) as e:
        await client(fake_gemini).generate(REQ)
    assert e.value.kind == "auth"


async def test_timeout_raises_timeout_error_quickly(fake_gemini):
    fake_gemini.delay = 1.5
    with pytest.raises(LLMTimeoutError):
        await client(fake_gemini, timeout=0.3).generate(REQ)


async def test_connection_failure_is_a_provider_error():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]   # a port nobody listens on
    c = GeminiInteractionsClient(FAKE_KEY, timeout_seconds=2, max_attempts=1, base_url=f"http://127.0.0.1:{port}")
    with pytest.raises(LLMProviderError) as e:
        await c.generate(REQ)
    assert e.value.kind == "connection" and e.value.retryable


# ---------------- unusable but "successful" responses ----------------
async def test_model_mismatch_is_an_error_not_a_silent_switch(fake_gemini):
    fake_gemini.mode = "wrong_model"
    with pytest.raises(LLMModelMismatchError, match="gemini-something-else"):
        await client(fake_gemini).generate(REQ)


async def test_unfinished_interaction_is_rejected(fake_gemini):
    fake_gemini.mode = "incomplete"
    with pytest.raises(LLMInvalidResponseError, match="in_progress"):
        await client(fake_gemini).generate(REQ)


async def test_empty_output_is_rejected(fake_gemini):
    fake_gemini.mode = "empty"
    with pytest.raises(LLMInvalidResponseError, match="empty"):
        await client(fake_gemini).generate(REQ)


# ---------------- configuration and secrecy ----------------
@pytest.mark.parametrize("key", ["", "   "])
def test_missing_api_key_is_a_configuration_error(key):
    with pytest.raises(LLMConfigurationError):
        GeminiInteractionsClient(key)


async def test_missing_model_is_a_configuration_error(fake_gemini):
    with pytest.raises(LLMConfigurationError):
        await client(fake_gemini).generate(REQ.model_copy(update={"model": ""}))


async def test_key_never_appears_in_errors_or_logs(fake_gemini, caplog):
    fake_gemini.mode, fake_gemini.error_message = "status:400", f"bad request, key={FAKE_KEY}"
    caplog.set_level(logging.DEBUG, logger="nio")
    with pytest.raises(LLMProviderError) as e:
        await client(fake_gemini).generate(REQ)
    assert FAKE_KEY not in str(e.value) and FAKE_KEY not in e.value.provider_message
    assert FAKE_KEY not in caplog.text
    fake_gemini.mode = "ok"
    await client(fake_gemini).generate(REQ)
    assert FAKE_KEY not in caplog.text and "pong" not in caplog.text  # metadata only, never prompts or answers


def test_settings_never_reveal_the_key():
    from app.config import Settings

    s = Settings(gemini_api_key=FAKE_KEY)
    for text in (repr(s), str(s), s.model_dump_json(), str(s.model_dump())):
        assert FAKE_KEY not in text
    assert s.gemini_api_key.get_secret_value() == FAKE_KEY


def test_silently_rerouted_models_are_rejected_in_settings():
    from pydantic import ValidationError

    from app.config import Settings

    for bad in ("gemini-2.5-flash", "gemini-3.7-flash", "gemini-3.5-flash", "gemini-2.5-pro", "Gemini 3", "models/gemini-3.8-flash", "gpt-4"):
        with pytest.raises(ValidationError):
            Settings(gemini_normalizer_model=bad)
    s = Settings(gemini_normalizer_model="gemini-3.5-flash-lite", gemini_answer_model="gemini-3.8-flash")
    assert (s.gemini_normalizer_model, s.gemini_answer_model) == ("gemini-3.5-flash-lite", "gemini-3.8-flash")
    assert Settings(gemini_normalizer_model="").gemini_normalizer_model == ""


# ---------------- hard total deadline (found necessary by a live run: one call lasted 53 s with timeout=15) ----------------
async def test_total_deadline_bounds_the_whole_call_even_when_per_attempt_timeout_is_long(fake_gemini):
    import time

    fake_gemini.delay = 5.0
    c = GeminiInteractionsClient(FAKE_KEY, timeout_seconds=30, max_attempts=2, deadline_seconds=0.5, base_url=fake_gemini.url)
    started = time.monotonic()
    with pytest.raises(LLMTimeoutError, match="0.5"):
        await c.generate(REQ)
    assert time.monotonic() - started < 2.0


async def test_deadline_bounds_retries_and_backoff_too(fake_gemini):
    import time

    fake_gemini.mode = "status:503"
    c = GeminiInteractionsClient(FAKE_KEY, timeout_seconds=5, max_attempts=4, deadline_seconds=0.3, base_url=fake_gemini.url)
    started = time.monotonic()
    with pytest.raises((LLMTimeoutError, LLMProviderError)):
        await c.generate(REQ)
    assert time.monotonic() - started < 1.5          # four attempts with backoff would take several seconds


async def test_calls_within_the_deadline_are_unaffected(fake_gemini):
    c = GeminiInteractionsClient(FAKE_KEY, timeout_seconds=5, max_attempts=2, deadline_seconds=10, base_url=fake_gemini.url)
    assert (await c.generate(REQ)).text == "pong"


def test_deadline_settings_defaults_and_validation():
    from pydantic import ValidationError

    from app.config import Settings

    s = Settings()
    assert (s.gemini_timeout_seconds, s.gemini_deadline_seconds, s.gemini_max_attempts) == (20.0, 20.0, 2)
    assert s.gemini_timeout_seconds == s.gemini_deadline_seconds          # the deadline must be the single effective limit
    for bad in (0, -1):
        with pytest.raises(ValidationError):
            Settings(gemini_deadline_seconds=bad)


# ---------------- daily quota (found live: 20 requests/day on the free tier for gemini-3.8-flash) ----------------
async def test_daily_quota_is_not_confused_with_a_momentary_rate_limit(fake_gemini, caplog):
    fake_gemini.mode = "status:429"
    fake_gemini.error_message = "Rate limit exceeded for model x (limit: 20 requests per day on Free Tier). Please retry in 22h40m52s."
    caplog.set_level(logging.WARNING, logger="nio.llm")
    with pytest.raises(LLMProviderError) as e:
        await client(fake_gemini).generate(REQ)
    assert e.value.kind == "quota" and not e.value.retryable and e.value.http_status == 429
    assert any(r.levelno >= logging.ERROR for r in caplog.records)          # operators must notice this one


async def test_plain_429_stays_a_retryable_rate_limit(fake_gemini):
    fake_gemini.mode, fake_gemini.error_message = "status:429", "Too many requests, slow down."
    with pytest.raises(LLMProviderError) as e:
        await client(fake_gemini).generate(REQ)
    assert e.value.kind == "rate_limit" and e.value.retryable
