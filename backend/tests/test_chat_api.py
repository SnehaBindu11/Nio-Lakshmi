"""The complete chat API (PROJECT_SPEC section 9) with the REAL MiniLM + ChromaDB + BM25 over an INVENTED knowledge base and
scripted fake models (no network, no real FAQ text). Live Gemini checks are in tests/live/test_api_live.py."""
import json
import re

import pytest
from fastapi.testclient import TestClient

from app.answering import AnswerService, FallbackMessages
from app.chat import ChatPipeline, RelevanceGate
from app.config import Settings
from app.ingestion.models import FAQRecord
from app.llm import LLMProviderError, LLMRequest, LLMResponse, LLMTimeoutError, LLMUsage
from app.main import create_app
from app.retrieval import BM25Index, FAQVectorStore, HybridRetriever, ensure_indexes
from app.sessions import SessionManager
from app.understanding import QueryUnderstandingService

KB = [
    FAQRecord(faq_id="S01", query="How do I reset my account password?", answer="Use the reset link on the sign-in page."),
    FAQRecord(faq_id="S02", query="What payment methods are accepted?", answer="We accept cards, UPI and bank transfer."),
    FAQRecord(faq_id="S03", query="How long does shipping take?", answer="Shipping takes 3 to 5 working days."),
    FAQRecord(faq_id="S04", query="Can I return a product after purchase?", answer="Products can be returned within 30 days."),
    FAQRecord(faq_id="S05", query="What are the office opening hours?", answer="The office is open from 9am to 6pm on weekdays."),
    FAQRecord(faq_id="K00", query="Which kettles do you sell?", answer="We sell the Brewmate K200 and the Brewmate K350."),
    FAQRecord(faq_id="K02", query="How much does the Brewmate K350 cost?", answer="The Brewmate K350 is priced at ₹2,299."),
    FAQRecord(faq_id="W1", query="What is the warranty on the Brewmate K350 kettle?", answer="The Brewmate K350 comes with a 1-year warranty."),
    FAQRecord(faq_id="W3", query="How long is the Brewmate K350 warranty?", answer="The Brewmate K350 has a 3-year warranty."),
]
FORGOT = "I forgot my password, how can I get back into my account?"
WEATHER = "What is the weather in Hyderabad today?"


class Normalizer:
    """Scripted stand-in for Flash-Lite: English pass-through, resolves 'second one' only from the last reply."""

    def __init__(self):
        self.requests, self.exc, self.override = [], None, {}

    async def generate(self, request: LLMRequest) -> LLMResponse:
        doc = json.loads(request.input_text)
        self.requests.append(doc)
        if self.exc:
            raise self.exc
        msg, hist = doc["user_message"], doc["conversation_history"]
        out = {"detected_language": "English", "normalized_query": msg, "entities": [], "response_language": "English",
               "language_requested_explicitly": False, "needs_clarification": False, "clarification_question": ""}
        if "second one" in msg.lower():
            names = re.findall(r"Brewmate K\d+", hist[-1]["assistant"]) if hist else []
            if len(names) >= 2:
                out.update(normalized_query=f"How much does the {names[1]} cost?", entities=[names[1]])
            else:
                out.update(needs_clarification=True, clarification_question="Which product do you mean?")
        out.update(self.override.get(msg, {}))
        return LLMResponse(text=json.dumps(out, ensure_ascii=False), model=request.model, usage=LLMUsage(input_tokens=100, output_tokens=20))


class Answerer:
    """Scripted stand-in for Flash: answers with the first evidence item verbatim unless told otherwise."""

    def __init__(self):
        self.requests, self.exc, self.payload = [], None, None

    async def generate(self, request: LLMRequest) -> LLMResponse:
        doc = json.loads(request.input_text)
        self.requests.append(doc)
        if self.exc:
            raise self.exc
        ev = doc["faq_evidence"][0]
        out = self.payload or {"status": "answered", "answer": ev["answer"], "used_faq_ids": [ev["faq_id"]]}
        return LLMResponse(text=json.dumps(out, ensure_ascii=False), model=request.model, usage=LLMUsage(input_tokens=300, output_tokens=40))


@pytest.fixture(scope="module")
def retriever(embedder, tmp_path_factory):
    base = tmp_path_factory.mktemp("api_index")
    store = FAQVectorStore(base / "chroma", "api_test")
    ensure_indexes(KB, store, embedder, base / "bm25.json")
    return HybridRetriever(store, BM25Index.load(base / "bm25.json"), embedder)


class Rig:
    def __init__(self, retriever, *, paid=True, **settings_kw):
        self.normalizer, self.answerer = Normalizer(), Answerer()
        defaults = {"max_message_length": 200, "rate_limit_requests": 1000}
        self.settings = Settings(**{**defaults, **settings_kw})
        fallbacks = FallbackMessages()
        self.pipeline = ChatPipeline(
            sessions=SessionManager(max_turns=10, expiry_minutes=30),
            understanding=QueryUnderstandingService(self.normalizer, model="normalizer-model", max_message_length=200),
            retriever=retriever, gate=RelevanceGate(self.settings.relevance_max_distance),
            answers=AnswerService(self.answerer, model="answer-model", fallbacks=fallbacks, faq_content_allowed=paid),
            fallbacks=fallbacks, max_evidence=5,
        )
        self.app = create_app(self.settings, self.pipeline)
        self.client = TestClient(self.app, raise_server_exceptions=False)

    def chat(self, message, session_id=None, **kw):
        body = {"message": message}
        if session_id is not None:
            body["session_id"] = session_id
        return self.client.post("/api/v1/chat", json=body, **kw)


@pytest.fixture
def rig(retriever):
    return Rig(retriever)


# ======================= happy path and the pipeline stages =======================
def test_first_message_creates_a_session_and_returns_a_grounded_answer(rig):
    r = rig.chat(FORGOT)
    assert r.status_code == 200
    body = r.json()
    assert set(body) == {"session_id", "answer", "detected_language", "status", "faq_ids", "session_expired"}
    assert body["status"] == "answered" and body["faq_ids"] == ["S01"] and body["answer"] == "Use the reset link on the sign-in page."
    assert body["detected_language"] == "English" and body["session_expired"] is False and len(body["session_id"]) == 32
    assert len(rig.normalizer.requests) == 1 and len(rig.answerer.requests) == 1                 # one call per model
    assert rig.answerer.requests[0]["faq_evidence"][0]["answer"] == KB[0].answer                 # original FAQ text, unaltered
    assert rig.answerer.requests[0]["user_question"] == FORGOT                                   # the ORIGINAL question reaches the answer step


def test_the_session_id_continues_the_conversation_and_follow_ups_use_it(rig):
    sid = rig.chat("Which kettles do you sell?").json()["session_id"]
    second = rig.chat("What is the price of the second one?", sid)
    assert second.status_code == 200 and second.json()["session_id"] == sid
    assert second.json()["status"] == "answered" and "2,299" in second.json()["answer"]
    ctx = rig.normalizer.requests[1]["conversation_history"]
    assert [t["user"] for t in ctx] == ["Which kettles do you sell?"] and ctx[0]["faq_ids"] == ["K00"]


def test_an_unrelated_question_is_stopped_by_the_relevance_gate_without_any_answer_model_call(rig):
    body = rig.chat(WEATHER).json()
    assert body["status"] == "fallback" and body["faq_ids"] == []
    assert body["answer"] == FallbackMessages().get("fallback", "English")
    assert rig.answerer.requests == []                                                           # no FAQ text sent anywhere


def test_only_candidates_within_the_threshold_are_sent_as_evidence(rig, retriever):
    """A good match must not drag weak candidates along: the evidence is exactly the fused candidates within the threshold."""
    result = retriever.retrieve(FORGOT)
    within = [c.faq_id for c in result.fused if c.semantic_distance is not None and c.semantic_distance <= rig.settings.relevance_max_distance]
    beyond = [c.faq_id for c in result.fused if c.semantic_distance is None or c.semantic_distance > rig.settings.relevance_max_distance]
    assert within and beyond, "the invented KB must contain both close and distant FAQs for this check"
    rig.chat(FORGOT)
    sent = [e["faq_id"] for e in rig.answerer.requests[0]["faq_evidence"]]
    assert sent == within[:5] and not set(sent) & set(beyond)


def test_the_evidence_is_capped_at_the_configured_maximum(retriever):
    r = Rig(retriever, relevance_max_distance=2.0, answer_max_evidence=3)                         # everything qualifies
    r.pipeline.max_evidence = 3
    r.chat(FORGOT)
    assert len(r.answerer.requests[0]["faq_evidence"]) == 3


def test_the_gate_threshold_is_configurable_and_a_strict_value_rejects_a_good_match(retriever):
    strict = Rig(retriever, relevance_max_distance=0.01)
    assert strict.chat(FORGOT).json()["status"] == "fallback" and strict.answerer.requests == []


def test_unresolvable_reference_returns_a_clarification_and_skips_retrieval_and_answering(rig):
    body = rig.chat("What is the price of the second one?").json()
    assert body["status"] == "clarification" and body["answer"] == "Which product do you mean?" and body["faq_ids"] == []
    assert rig.answerer.requests == []


def test_conflicting_faqs_give_the_conflict_message(rig):
    rig.answerer.payload = {"status": "conflict", "answer": "ignored model text", "used_faq_ids": ["W1", "W3"]}
    body = rig.chat("What is the warranty on the Brewmate K350 kettle?").json()
    assert body["status"] == "conflict" and body["faq_ids"] == ["W1", "W3"]
    assert body["answer"] == FallbackMessages().get("conflict", "English")


def test_answer_model_not_found_becomes_the_fallback_status(rig):
    rig.answerer.payload = {"status": "not_found", "answer": "", "used_faq_ids": []}
    body = rig.chat(FORGOT).json()
    assert body["status"] == "fallback" and body["answer"] == FallbackMessages().get("fallback", "English") and body["faq_ids"] == []


def test_partial_answers_pass_through(rig):
    rig.answerer.payload = {"status": "partial", "answer": "Use the reset link on the sign-in page. I do not have more details.", "used_faq_ids": ["S01"]}
    body = rig.chat(FORGOT).json()
    assert body["status"] == "partial" and body["faq_ids"] == ["S01"]


def test_fallback_and_clarification_follow_the_users_language(rig):
    hindi_weather = "आज हैदराबाद में मौसम कैसा है?"
    rig.normalizer.override[hindi_weather] = {"detected_language": "Hindi", "response_language": "Hindi", "normalized_query": WEATHER}
    body = rig.chat(hindi_weather).json()
    assert body["status"] == "fallback" and body["detected_language"] == "Hindi"
    assert body["answer"] == FallbackMessages().get("fallback", "Hindi")
    telugu = "మీ దగ్గర ఏ ఏ ప్రొడక్ట్స్ ఉన్నాయి?"
    rig.normalizer.override[telugu] = {"detected_language": "Telugu", "response_language": "Telugu", "needs_clarification": True,
                                       "clarification_question": "మీరు ఏ ప్రొడక్ట్ గురించి అడుగుతున్నారు?"}
    c = rig.chat(telugu).json()
    assert c["status"] == "clarification" and c["detected_language"] == "Telugu" and c["answer"].startswith("మీరు ఏ")


def test_a_latin_message_cannot_be_reported_as_hindi_or_telugu(rig):
    rig.normalizer.override[WEATHER] = {"detected_language": "Hindi", "response_language": "Hindi"}      # a model mistake
    body = rig.chat(WEATHER).json()
    assert body["detected_language"] == "Hinglish" and body["answer"] == FallbackMessages().get("fallback", "Hinglish")   # script rule corrects it


def test_a_failed_message_is_not_remembered_and_the_session_stays_usable(rig):
    sid = rig.chat("Which kettles do you sell?").json()["session_id"]
    rig.normalizer.exc = LLMTimeoutError("slow")
    assert rig.chat("anything", sid).status_code == 504
    rig.normalizer.exc = None
    assert [t.user for t in rig.pipeline.sessions.history(sid)] == ["Which kettles do you sell?"]
    assert rig.chat("What is the price of the second one?", sid).json()["status"] == "answered"


def test_history_numbers_never_become_facts_through_the_api(rig):
    sid = rig.chat("Which kettles do you sell?").json()["session_id"]
    rig.pipeline.sessions.record_turn(sid, user="old", assistant="The Brewmate K350 costs ₹999.")
    rig.pipeline.sessions.record_turn(sid, user="list again", assistant="We sell the Brewmate K200 and the Brewmate K350.")
    rig.answerer.payload = {"status": "answered", "answer": "The Brewmate K350 costs ₹999.", "used_faq_ids": ["K02"]}
    r = rig.chat("What is the price of the second one?", sid)
    assert r.status_code == 502 and r.json()["error_code"] == "ai_invalid_response"


# ======================= sessions through the API =======================
def test_unknown_but_well_formed_session_id_starts_a_new_conversation_and_says_so(rig):
    r = rig.chat(FORGOT, "A" * 32)
    assert r.status_code == 200 and r.json()["session_expired"] is True and r.json()["session_id"] != "A" * 32


@pytest.mark.parametrize("bad", ["", "short", "a" * 65, "has space inside id!!", "../../etc/passwd" * 2, "x;DROP TABLE" * 3])
def test_malformed_session_ids_are_rejected(rig, bad):
    r = rig.chat(FORGOT, bad)
    assert r.status_code == 422 and r.json()["error_code"] == "invalid_session_id"
    assert (not bad or bad not in r.text) and rig.normalizer.requests == []


def test_two_sessions_never_share_context(rig):
    a = rig.chat("Which kettles do you sell?").json()["session_id"]
    b = rig.chat("What is the price of the second one?")                                         # new session, same words
    assert b.json()["status"] == "clarification" and b.json()["session_id"] != a
    assert rig.normalizer.requests[-1]["conversation_history"] == []


def test_reset_issues_a_new_session_id_and_clears_the_old_context(rig):
    old = rig.chat("Which kettles do you sell?").json()["session_id"]
    r = rig.client.post("/api/v1/sessions/reset", json={"session_id": old})
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "reset" and body["previous_session_found"] is True and body["session_id"] != old
    with pytest.raises(Exception):
        rig.pipeline.sessions.history(old)                                                        # the old conversation is gone
    follow = rig.chat("What is the price of the second one?", body["session_id"])                # fresh context
    assert follow.json()["status"] == "clarification" and follow.json()["session_id"] == body["session_id"]
    again = rig.chat("What is the price of the second one?", old)                                  # the old id no longer works
    assert again.json()["session_expired"] is True


def test_reset_of_unknown_or_missing_session_still_returns_a_fresh_id(rig):
    r1 = rig.client.post("/api/v1/sessions/reset", json={"session_id": "B" * 32}).json()
    r2 = rig.client.post("/api/v1/sessions/reset", json={}).json()
    assert r1["previous_session_found"] is False and r2["previous_session_found"] is False and r1["session_id"] != r2["session_id"]


def test_reset_validates_the_session_id(rig):
    r = rig.client.post("/api/v1/sessions/reset", json={"session_id": "nope"})
    assert r.status_code == 422 and r.json()["error_code"] == "invalid_session_id"
    assert rig.client.post("/api/v1/sessions/reset", json={"session_id": "B" * 32, "extra": 1}).status_code == 422


# ======================= request validation =======================
@pytest.mark.parametrize("payload", [
    {}, {"message": ""}, {"message": "   "}, {"message": 5}, {"message": None}, {"message": ["a"]}, {"message": "hi", "unexpected": 1},
    {"message": "bad\x00char"}, {"message": "bell\x07"}, {"message": "ok", "session_id": 123},
])
def test_invalid_requests_are_rejected_without_echoing_the_input(rig, payload):
    r = rig.client.post("/api/v1/chat", json=payload)
    assert r.status_code == 422 and r.json()["error_code"] in {"invalid_request"}
    assert set(r.json()) == {"status", "error_code", "message", "retryable"}
    assert "bad" not in r.text.replace("bad request", "") and rig.normalizer.requests == []


def test_non_json_and_wrong_content_type_are_rejected(rig):
    assert rig.client.post("/api/v1/chat", content=b"not json", headers={"content-type": "application/json"}).status_code == 422
    assert rig.client.post("/api/v1/chat", content="message=hi", headers={"content-type": "text/plain"}).status_code == 422
    assert rig.client.get("/api/v1/chat").status_code == 405


def test_message_length_boundary_uses_the_configured_maximum(rig):
    ok = rig.chat("a" * 200)                                                                      # exactly MAX_MESSAGE_LENGTH
    too_long = rig.chat("a" * 201)
    assert ok.status_code == 200
    assert too_long.status_code == 422 and too_long.json()["error_code"] == "message_too_long"
    assert "200" in too_long.json()["message"] and "aaaa" not in too_long.text


def test_newlines_and_unicode_are_accepted(rig):
    assert rig.chat("Line one\nLine two: మీ దగ్గర ఏ ఏ ప్రొడక్ట్స్ ఉన్నాయి? ₹1,50,000").status_code == 200


def test_an_oversized_body_is_rejected_before_parsing(rig):
    r = rig.client.post("/api/v1/chat", content=b'{"message": "' + b"x" * 40_000 + b'"}', headers={"content-type": "application/json"})
    assert r.status_code == 413 and r.json()["error_code"] == "request_too_large" and rig.normalizer.requests == []


def test_an_oversized_chunked_body_without_content_length_is_also_rejected(rig):
    def chunks():
        for _ in range(10):
            yield b"x" * 4000
    r = rig.client.post("/api/v1/chat", content=chunks(), headers={"content-type": "application/json"})
    assert r.status_code == 413


# ======================= friendly errors =======================
def test_deadline_timeout_gives_a_friendly_504_in_the_users_language(rig):
    rig.normalizer.exc = LLMTimeoutError("deadline")
    r = rig.chat(FORGOT)
    assert r.status_code == 504 and r.json() == {"status": "error", "error_code": "ai_timeout", "retryable": True,
                                                 "message": "Sorry, this is taking longer than expected. Please try again in a moment."}
    rig.normalizer.override.clear()
    telugu = "మీ దగ్గర ఏ ఏ ప్రొడక్ట్స్ ఉన్నాయి?"
    t = rig.chat(telugu)
    assert t.status_code == 504 and re.search("[ఀ-౿]", t.json()["message"])               # Telugu text even though understanding failed


def test_daily_quota_gives_a_friendly_non_retryable_503(rig):
    rig.normalizer.exc = LLMProviderError("quota", "x", http_status=429, provider_message="limit: 20 requests per day on Free Tier")
    r = rig.chat(FORGOT)
    assert r.status_code == 503 and r.json()["error_code"] == "ai_quota_exceeded" and r.json()["retryable"] is False
    assert r.json()["message"] == "Sorry, I've reached my daily limit for answering questions. Please try again tomorrow."
    assert "20" not in r.text and "Free" not in r.text and "Retry-After" not in r.headers


def test_answer_step_failures_use_the_language_detected_by_understanding(rig):
    msg = "Brewmate K350 की कीमत क्या है?"
    rig.normalizer.override[msg] = {"detected_language": "Hindi", "response_language": "Hindi", "normalized_query": "How much does the Brewmate K350 cost?", "entities": ["Brewmate K350"]}
    rig.answerer.exc = LLMProviderError("quota", "x", http_status=429)
    r = rig.chat(msg)
    assert r.status_code == 503 and r.json()["message"] == "क्षमा करें, प्रश्नों का उत्तर देने की मेरी दैनिक सीमा पूरी हो गई है। कृपया कल फिर से प्रयास करें।"


@pytest.mark.parametrize("exc,status,code", [
    (LLMProviderError("rate_limit", "x", http_status=429), 429, "ai_busy"),
    (LLMProviderError("server", "x", http_status=503), 503, "ai_unavailable"),
    (LLMProviderError("auth", "x", http_status=400, provider_message="API key not valid AIzaSECRET"), 503, "ai_unavailable"),
])
def test_other_provider_failures_never_leak_internals(rig, exc, status, code):
    rig.normalizer.exc = exc
    r = rig.chat(FORGOT)
    assert r.status_code == status and r.json()["error_code"] == code
    assert not re.search(r"AIza|gemini|google|api key|HTTP \d", r.text, re.I)


def test_unusable_model_output_is_a_friendly_502(rig):
    rig.answerer.payload = {"status": "answered", "answer": "Call us on 9876543210.", "used_faq_ids": ["S01"]}
    r = rig.chat(FORGOT)
    assert r.status_code == 502 and r.json()["error_code"] == "ai_invalid_response" and "9876543210" not in r.text


def test_retrieval_problems_are_a_friendly_503(rig, monkeypatch):
    from app.retrieval import IndexNotReadyError

    def broken(_):
        raise IndexNotReadyError("indexes missing at /home/secret/path")
    monkeypatch.setattr(rig.pipeline.retriever, "retrieve", broken)
    r = rig.chat(FORGOT)
    assert r.status_code == 503 and r.json()["error_code"] == "service_unavailable" and "secret" not in r.text


def test_unexpected_exceptions_return_generic_json_without_a_traceback(rig, monkeypatch):
    monkeypatch.setattr(rig.pipeline.retriever, "retrieve", lambda _: (_ for _ in ()).throw(RuntimeError("SECRET internal detail")))
    r = rig.chat(FORGOT)
    assert r.status_code == 500 and r.json()["error_code"] == "internal_error"
    assert "SECRET" not in r.text and "Traceback" not in r.text


# ======================= FAQ content and the paid-tier switch =======================
def test_while_the_paid_switch_is_off_no_faq_text_reaches_the_answer_model(retriever):
    r = Rig(retriever, paid=False)
    resp = r.chat(FORGOT)
    assert resp.status_code == 503 and resp.json()["error_code"] == "ai_unavailable" and resp.json()["retryable"] is False
    assert r.answerer.requests == []                                                              # fail closed: nothing was sent
    assert "GEMINI_PAID" not in resp.text and "paid" not in resp.text.lower()
    assert r.chat(WEATHER).json()["status"] == "fallback"                                         # paths without FAQ content still work
    assert r.chat("What is the price of the second one?").json()["status"] == "clarification"


# ======================= rate limiting =======================
def test_chat_requests_are_rate_limited_per_client_with_a_friendly_429(retriever):
    r = Rig(retriever, rate_limit_requests=3, rate_limit_window_seconds=60)
    codes = [r.chat(FORGOT).status_code for _ in range(5)]
    assert codes == [200, 200, 200, 429, 429]
    blocked = r.chat(FORGOT)
    assert blocked.json()["error_code"] == "rate_limited" and blocked.json()["retryable"] is True
    assert int(blocked.headers["Retry-After"]) >= 1 and blocked.json()["message"] == "You're sending messages too quickly. Please wait a moment and try again."
    assert len(r.normalizer.requests) == 3                                                        # blocked requests cost nothing


def test_reset_shares_the_same_limit_and_health_is_never_limited(retriever):
    r = Rig(retriever, rate_limit_requests=2, rate_limit_window_seconds=60)
    assert [r.client.post("/api/v1/sessions/reset", json={}).status_code for _ in range(3)] == [200, 200, 429]
    assert all(r.client.get("/health").status_code == 200 for _ in range(10))


def test_the_limit_resets_after_the_window(retriever):
    from app.api.rate_limit import SlidingWindowLimiter

    now = [0.0]
    r = Rig(retriever)
    r.app.state.limiter = SlidingWindowLimiter(2, 60, clock=lambda: now[0])
    assert [r.chat(FORGOT).status_code for _ in range(3)] == [200, 200, 429]
    now[0] = 61.0
    assert r.chat(FORGOT).status_code == 200


# ======================= CORS: explicit localhost origins only =======================
ALLOWED = "http://localhost:5173"


def test_allowed_origin_gets_exact_cors_headers_and_never_a_wildcard(rig):
    r = rig.client.post("/api/v1/chat", json={"message": FORGOT}, headers={"Origin": ALLOWED})
    assert r.headers["access-control-allow-origin"] == ALLOWED
    assert "access-control-allow-credentials" not in r.headers and r.headers.get("access-control-allow-origin") != "*"
    assert "x-request-id" in r.headers["access-control-expose-headers"].lower()


def test_retry_after_is_exposed_to_the_browser_on_rate_limited_responses(retriever):
    """Without Access-Control-Expose-Headers a cross-origin page cannot read Retry-After and would fall back to a default."""
    r = Rig(retriever, rate_limit_requests=1)
    r.client.post("/api/v1/chat", json={"message": FORGOT}, headers={"Origin": ALLOWED})
    limited = r.client.post("/api/v1/chat", json={"message": FORGOT}, headers={"Origin": ALLOWED})
    assert limited.status_code == 429 and limited.headers["retry-after"].isdigit()
    exposed = {h.strip().lower() for h in limited.headers["access-control-expose-headers"].split(",")}
    assert {"retry-after", "x-request-id"} <= exposed


def test_preflight_for_the_allowed_origin(rig):
    r = rig.client.options("/api/v1/chat", headers={"Origin": ALLOWED, "Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "content-type"})
    assert r.status_code == 200 and r.headers["access-control-allow-origin"] == ALLOWED
    assert set(m.strip() for m in r.headers["access-control-allow-methods"].split(",")) == {"GET", "POST", "OPTIONS"}
    allowed = {h.strip().lower() for h in r.headers["access-control-allow-headers"].split(",")}
    assert "content-type" in allowed and "authorization" not in allowed and "*" not in allowed          # CORS-safelisted extras are standard


@pytest.mark.parametrize("origin", ["https://evil.example", "http://localhost.evil.com", "http://localhost:5173.evil.com", "http://evil.com:5173",
                                    "null", "https://localhost:5173", "http://localhost:9999", "http://127.0.0.1:5173.attacker.io", "*"])
def test_other_origins_never_receive_cors_permission(rig, origin):
    r = rig.client.post("/api/v1/chat", json={"message": FORGOT}, headers={"Origin": origin})
    assert "access-control-allow-origin" not in r.headers
    pre = rig.client.options("/api/v1/chat", headers={"Origin": origin, "Access-Control-Request-Method": "POST"})
    assert "access-control-allow-origin" not in pre.headers and pre.status_code == 400


def test_error_responses_carry_cors_headers_too(retriever):
    r = Rig(retriever, rate_limit_requests=1)
    r.client.post("/api/v1/chat", json={"message": FORGOT}, headers={"Origin": ALLOWED})
    limited = r.client.post("/api/v1/chat", json={"message": FORGOT}, headers={"Origin": ALLOWED})
    big = r.client.post("/api/v1/chat", content=b"x" * 40_000, headers={"Origin": ALLOWED, "content-type": "application/json"})
    assert limited.status_code == 429 and limited.headers["access-control-allow-origin"] == ALLOWED
    assert big.status_code == 413 and big.headers["access-control-allow-origin"] == ALLOWED


@pytest.mark.parametrize("value", ["*", "http://example.com", "http://example.com:5173", "https://*.example.com", "https://example.com/", "https://example.com/path",
                                   "https://example.com?x=1", "https://user:pw@example.com", "https://203.0.113.7", "https://203.0.113.7:8443", "https://[::1]", "https://localhost",
                                   "https://EXAMPLE.com", "https://example", "https://-bad.example.com", "https://exa mple.com", "https://example.com:", "https://example.com:abc",
                                   "https://example.com,*", "ftp://example.com", "//example.com", "https://.example.com", "https://example..com",
                                   "https://http://example.com", "https://example.com.", "http://localhost:5173/", "http://localhost:5173/path",
                                   "localhost:5173", "http://localhost:5173,*", "http://*.localhost:5173", "http://localhost.evil.com", "ftp://localhost"])
def test_settings_reject_wildcards_paths_ip_addresses_and_plain_http_for_real_hosts(value):
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        Settings(frontend_allowed_origins=value)


@pytest.mark.parametrize("value", ["http://localhost:5173", "http://127.0.0.1:3000", "http://[::1]:5173", "http://localhost", "http://localhost:5173, http://127.0.0.1:5173",
                                   "https://example.com", "https://www.example.com", "https://shop.example.co.in:8443", "https://example.com, http://localhost:5173",
                                   "https://xn--e1afmkfd.xn--p1ai"])
def test_settings_accept_exact_https_origins_and_http_localhost(value):
    assert Settings(frontend_allowed_origins=value).allowed_origins


def test_empty_origin_list_disables_cors_entirely(retriever):
    r = Rig(retriever, frontend_allowed_origins="")
    resp = r.client.post("/api/v1/chat", json={"message": FORGOT}, headers={"Origin": ALLOWED})
    assert resp.status_code == 200 and "access-control-allow-origin" not in resp.headers


# ======================= health, docs, startup, logging =======================
def test_health_reports_readiness(rig):
    assert rig.client.get("/health").json() == {"status": "ok", "app": rig.settings.app_name, "version": rig.settings.app_version, "ready": True}
    assert TestClient(create_app(rig.settings)).get("/health").json()["ready"] is False


def test_interactive_docs_are_only_available_in_development(retriever):
    assert TestClient(create_app(Settings(environment="development"))).get("/docs").status_code == 200
    prod = TestClient(create_app(Settings(environment="production")))
    assert [prod.get(p).status_code for p in ("/docs", "/redoc", "/openapi.json")] == [404, 404, 404]


def test_startup_without_a_key_keeps_the_service_up_but_not_ready():
    s = Settings(gemini_api_key=None, gemini_normalizer_model="gemini-3.5-flash-lite", gemini_answer_model="gemini-3.8-flash")
    with TestClient(create_app(s), raise_server_exceptions=False) as c:
        assert c.get("/health").json()["ready"] is False
        r = c.post("/api/v1/chat", json={"message": "hi"})
        assert r.status_code == 503 and r.json()["error_code"] == "service_unavailable"
        assert c.post("/api/v1/sessions/reset", json={}).status_code == 503


def test_startup_refuses_multiple_workers(rig, monkeypatch):
    from app.sessions import MultipleWorkersError

    monkeypatch.setenv("WEB_CONCURRENCY", "4")
    with pytest.raises(MultipleWorkersError):
        with TestClient(create_app(rig.settings, rig.pipeline)):
            pass


def test_logs_are_structured_and_contain_no_user_text_answers_or_session_ids(rig, caplog):
    import logging

    caplog.set_level(logging.DEBUG)
    r = rig.chat(FORGOT)
    sid = r.json()["session_id"]
    text = "\n".join(rec.getMessage() + " " + json.dumps({k: str(v) for k, v in rec.__dict__.items()}, default=str) for rec in caplog.records)
    assert "forgot my password" not in text and KB[0].answer not in text and sid not in text
    chat_logs = [rec for rec in caplog.records if rec.name == "nio.chat"]
    assert chat_logs and chat_logs[0].status == "answered" and set(chat_logs[0].timings_ms) >= {"understand", "retrieve", "answer"}


def test_every_response_has_a_fresh_server_generated_request_id(rig):
    ids = {rig.client.get("/health", headers={"X-Request-ID": "client-chosen"}).headers["x-request-id"] for _ in range(5)}
    assert len(ids) == 5 and "client-chosen" not in ids and all(re.fullmatch(r"[0-9a-f]{16}", i) for i in ids)


def test_the_json_formatter_emits_valid_json_with_the_request_id():
    import logging

    from app.logging_config import JsonFormatter, request_id_var

    token = request_id_var.set("abc123")
    try:
        rec = logging.LogRecord("nio.test", logging.INFO, __file__, 1, "hello %s", ("world",), None)
        rec.status = 200
        line = json.loads(JsonFormatter().format(rec))
    finally:
        request_id_var.reset(token)
    assert line["msg"] == "hello world" and line["request_id"] == "abc123" and line["status"] == 200 and line["level"] == "INFO"


# ======================= concurrency =======================
@pytest.mark.anyio
async def test_simultaneous_messages_in_one_session_are_serialised_so_the_second_sees_the_first(retriever):
    import asyncio

    import httpx

    r = Rig(retriever)
    sid = r.chat(FORGOT).json()["session_id"]
    original = r.normalizer.generate

    async def slow(request):
        await asyncio.sleep(0.05)                       # long enough for both requests to be in flight together
        return await original(request)
    r.normalizer.generate = slow
    before = len(r.normalizer.requests)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=r.app), base_url="http://testserver") as ac:
        a, b = await asyncio.gather(ac.post("/api/v1/chat", json={"message": "How long does shipping take?", "session_id": sid}),
                                    ac.post("/api/v1/chat", json={"message": "Can I return a product after purchase?", "session_id": sid}))
    assert a.status_code == b.status_code == 200
    seen = sorted(len(req["conversation_history"]) for req in r.normalizer.requests[before:])
    assert seen == [1, 2]                                # with the lock the later message sees the earlier one; without it both see 1
    assert len(r.pipeline.sessions.history(sid)) == 3


@pytest.mark.anyio
async def test_different_sessions_are_processed_concurrently(retriever):
    import asyncio
    import time

    import httpx

    r = Rig(retriever)
    a, b = r.chat(FORGOT).json()["session_id"], r.chat(FORGOT).json()["session_id"]
    original = r.normalizer.generate

    async def slow(request):
        await asyncio.sleep(0.2)
        return await original(request)
    r.normalizer.generate = slow
    started = time.monotonic()
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=r.app), base_url="http://testserver") as ac:
        await asyncio.gather(ac.post("/api/v1/chat", json={"message": FORGOT, "session_id": a}), ac.post("/api/v1/chat", json={"message": FORGOT, "session_id": b}))
    assert time.monotonic() - started < 0.38             # two 0.2 s calls overlapped (sequential would take >= 0.4 s)


def test_only_the_specified_endpoints_exist_and_there_is_no_public_reindex_endpoint(retriever):
    app = create_app(Settings(environment="production"))
    paths = app.openapi()["paths"]                                          # authoritative inventory, works with docs disabled
    assert set(paths) == {"/health", "/api/v1/chat", "/api/v1/sessions/reset"}
    assert set(paths["/api/v1/chat"]) == {"post"} and set(paths["/api/v1/sessions/reset"]) == {"post"} and set(paths["/health"]) == {"get"}
    c = TestClient(app)
    for forbidden in ("/api/v1/ingest", "/api/v1/reindex", "/api/v1/admin", "/ingest", "/reindex", "/admin"):
        assert c.post(forbidden).status_code in (404, 405)


# ======================= greetings and thanks (fixed replies, no model) =======================
@pytest.mark.parametrize("message,kind,language", [("Hello!", "greeting", "English"), ("Thanks 🙏", "thanks", "English"), ("నమస్కారం", "greeting", "Telugu"),
                                                    ("धन्यवाद", "thanks", "Hindi"), ("namaste", "greeting", "Hinglish"), ("dhanyavadalu", "thanks", "Tenglish")])
def test_greetings_and_thanks_get_fixed_replies_without_any_model_call(rig, message, kind, language):
    r = rig.chat(message)
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "smalltalk" and body["faq_ids"] == [] and body["detected_language"] == language
    assert body["answer"] == FallbackMessages().get(kind, language) and len(body["session_id"]) == 32
    assert rig.normalizer.requests == [] and rig.answerer.requests == []                          # nothing is sent to any model


def test_small_talk_works_while_the_paid_switch_is_off_and_when_the_models_are_down(retriever):
    r = Rig(retriever, paid=False)
    r.normalizer.exc = LLMTimeoutError("down")
    assert r.chat("hello").json()["status"] == "smalltalk" and r.chat("thanks").json()["status"] == "smalltalk"


def test_small_talk_is_not_remembered_so_follow_ups_still_see_the_real_previous_answer(rig):
    sid = rig.chat("Which kettles do you sell?").json()["session_id"]
    assert rig.chat("thanks!", sid).json()["session_id"] == sid
    assert [t.user for t in rig.pipeline.sessions.history(sid)] == ["Which kettles do you sell?"]
    follow = rig.chat("What is the price of the second one?", sid).json()
    assert follow["status"] == "answered" and "2,299" in follow["answer"]                          # the list is still the last reply


def test_a_question_that_merely_starts_with_a_greeting_is_answered_normally(rig):
    body = rig.chat("hello, " + FORGOT).json()
    assert body["status"] != "smalltalk" and len(rig.normalizer.requests) == 1


def test_small_talk_starts_or_continues_sessions_like_any_message_and_counts_against_the_rate_limit(retriever):
    r = Rig(retriever, rate_limit_requests=2)
    sid = r.chat("hello").json()["session_id"]
    assert r.chat("hi", sid).json()["session_id"] == sid
    assert r.chat("hello", sid).status_code == 429
    assert Rig(retriever).chat("hello", "A" * 32).json()["session_expired"] is True


def test_a_configured_https_origin_gets_exact_cors_headers_and_others_do_not(retriever):
    r = Rig(retriever, frontend_allowed_origins="https://www.example.com, http://localhost:5173")
    ok = r.client.post("/api/v1/chat", json={"message": FORGOT}, headers={"Origin": "https://www.example.com"})
    assert ok.headers["access-control-allow-origin"] == "https://www.example.com"
    for other in ["https://example.com", "http://www.example.com", "https://www.example.com.evil.io", "https://evil.example"]:
        bad = r.client.post("/api/v1/chat", json={"message": FORGOT}, headers={"Origin": other})
        assert "access-control-allow-origin" not in bad.headers
        assert "access-control-allow-origin" not in r.client.options("/api/v1/chat", headers={"Origin": other, "Access-Control-Request-Method": "POST"}).headers
