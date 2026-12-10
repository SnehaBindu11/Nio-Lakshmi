import re
import time

import pytest
from fastapi.testclient import TestClient

from app.api.errors import to_error_response
from app.api.user_messages import LANGUAGES, MESSAGES, message_for
from app.llm import (
    GeminiInteractionsClient, LLMConfigurationError, LLMInvalidResponseError, LLMModelMismatchError, LLMProviderError, LLMTimeoutError,
)
from app.main import create_app
from app.understanding import QueryUnderstandingService
from app.understanding.language import script_counts

FORBIDDEN_IN_USER_TEXT = re.compile(r"gemini|google|api|key|model|token|provider|exception|traceback|http|\d", re.IGNORECASE)


@pytest.mark.parametrize("exc,status,code,retryable", [
    (LLMTimeoutError("20s"), 504, "ai_timeout", True),
    (LLMProviderError("rate_limit", "x", http_status=429), 429, "ai_busy", True),
    (LLMProviderError("server", "x", http_status=503), 503, "ai_unavailable", True),
    (LLMProviderError("connection", "x"), 503, "ai_unavailable", True),
    (LLMProviderError("auth", "x", http_status=400), 503, "ai_unavailable", False),
    (LLMProviderError("not_found", "x", http_status=404), 503, "ai_unavailable", False),
    (LLMProviderError("bad_request", "x", http_status=400), 503, "ai_unavailable", False),
    (LLMConfigurationError("missing key"), 503, "ai_unavailable", False),
    (LLMInvalidResponseError("bad json"), 502, "ai_invalid_response", True),
    (LLMModelMismatchError("other model"), 502, "ai_invalid_response", True),
    (RuntimeError("boom"), 500, "internal_error", True),
])
def test_exception_to_http_mapping(exc, status, code, retryable):
    s, body, _ = to_error_response(exc)
    assert (s, body.error_code, body.retryable, body.status) == (status, code, retryable, "error")


def test_retry_after_headers_for_busy_and_unavailable():
    assert to_error_response(LLMProviderError("rate_limit", "x"))[2] == {"Retry-After": "10"}
    assert to_error_response(LLMProviderError("server", "x"))[2] == {"Retry-After": "30"}
    assert to_error_response(LLMTimeoutError("t"))[2] == {}


def test_every_kind_exists_in_every_language_and_is_safe_text():
    for kind, per_language in MESSAGES.items():
        assert set(per_language) == set(LANGUAGES), kind
        for language, text in per_language.items():
            assert text.strip() and not FORBIDDEN_IN_USER_TEXT.search(text), (kind, language, text)
            tel, dev, total = script_counts(text)
            if language == "Telugu":
                assert tel / total > 0.8
            elif language == "Hindi":
                assert dev / total > 0.8
            else:
                assert tel == 0 and dev == 0     # Latin script for English, Tenglish, Hinglish


def test_unknown_language_falls_back_to_english_and_language_is_respected():
    assert message_for("timeout", "Mixed") == message_for("timeout", "English")
    assert message_for("timeout", "Telugu") != message_for("timeout", "English")
    assert to_error_response(LLMTimeoutError("t"), "Hindi")[1].message == MESSAGES["timeout"]["Hindi"]


def test_provider_details_never_reach_the_user():
    exc = LLMProviderError("server", "The AI provider rejected the request.", http_status=503, provider_message="SECRET-DETAIL key=AIza123 model gemini-3.5-flash-lite")
    body = to_error_response(exc)[1].model_dump_json()
    assert "SECRET-DETAIL" not in body and "AIza123" not in body and "gemini" not in body.lower()


# ---------------- through the real FastAPI app ----------------
def app_with_routes(fake=None):
    app = create_app()

    @app.get("/_t/{name}")
    async def raiser(name: str):
        if name == "timeout":
            raise LLMTimeoutError("internal 20 s detail")
        if name == "boom":
            raise RuntimeError("SECRET internal stack detail")
        if name == "deadline":
            client = GeminiInteractionsClient("AIza-FAKE-0123456789", timeout_seconds=30, max_attempts=2, deadline_seconds=0.5, base_url=fake.url)
            await QueryUnderstandingService(client, model="gemini-3.5-flash-lite").understand("What is the price of the Zento X-450?")
        return {"ok": True}

    return TestClient(app, raise_server_exceptions=False)


def test_global_handler_returns_friendly_json_for_llm_errors():
    r = app_with_routes().get("/_t/timeout")
    assert r.status_code == 504 and r.headers["content-type"].startswith("application/json")
    body = r.json()
    assert set(body) == {"status", "error_code", "message", "retryable"}
    assert body["error_code"] == "ai_timeout" and body["message"] == MESSAGES["timeout"]["English"]
    assert "internal 20 s detail" not in r.text


def test_unhandled_errors_return_generic_json_without_internal_detail():
    r = app_with_routes().get("/_t/boom")
    assert r.status_code == 500 and r.json()["error_code"] == "internal_error"
    assert "SECRET" not in r.text and "Traceback" not in r.text and "RuntimeError" not in r.text


def test_when_the_20s_style_deadline_hits_the_api_returns_a_friendly_504_quickly(fake_gemini):
    fake_gemini.delay = 5.0                                   # provider far slower than the deadline (0.5 s here)
    started = time.monotonic()
    r = app_with_routes(fake_gemini).get("/_t/deadline")
    assert time.monotonic() - started < 3.0
    assert r.status_code == 504
    body = r.json()
    assert body["error_code"] == "ai_timeout" and body["retryable"] is True
    assert body["message"] == "Sorry, this is taking longer than expected. Please try again in a moment."
    assert not re.search(r"gemini|google|deadline|seconds|AIza", r.text, re.IGNORECASE)


def test_normal_routes_are_unaffected():
    assert app_with_routes().get("/_t/fine").json() == {"ok": True}
    assert TestClient(create_app()).get("/health").status_code == 200


def test_phase6_errors_map_to_friendly_responses():
    from app.answering import InvalidAnswerError, PaidTierNotConfirmedError

    status, body, _ = to_error_response(InvalidAnswerError("ungrounded_number"))
    assert (status, body.error_code, body.retryable) == (502, "ai_invalid_response", True)
    status, body, _ = to_error_response(PaidTierNotConfirmedError("GEMINI_PAID_TIER_CONFIRMED details"))
    assert (status, body.error_code, body.retryable) == (503, "ai_unavailable", False)
    assert "GEMINI_PAID" not in body.model_dump_json() and "paid" not in body.message.lower()


def test_quota_exhaustion_gets_its_own_friendly_non_retryable_message():
    status, body, headers = to_error_response(LLMProviderError("quota", "x", http_status=429, provider_message="limit: 20 requests per day"))
    assert (status, body.error_code, body.retryable) == (503, "ai_quota_exceeded", False)
    assert body.message == "Sorry, I've reached my daily limit for answering questions. Please try again tomorrow."
    assert "Retry-After" not in headers and "20" not in body.message and "free" not in body.message.lower()
    assert to_error_response(LLMProviderError("quota", "x"), "Hindi")[1].message == MESSAGES["quota"]["Hindi"]


def test_retrieval_failures_are_reported_as_service_unavailable():
    from app.retrieval import IndexNotReadyError

    status, body, _ = to_error_response(IndexNotReadyError("indexes missing at /secret/path"))
    assert (status, body.error_code, body.retryable) == (503, "service_unavailable", False)
    assert "secret" not in body.model_dump_json()
