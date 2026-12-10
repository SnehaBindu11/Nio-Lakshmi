"""End-to-end through the REAL HTTP app with BOTH real Gemini models, over an INVENTED knowledge base (5 calls in total).
The privacy switch is enabled here ONLY because every request passes the guard and the KB is invented.
    RUN_LIVE_GEMINI=1 pytest -m live tests/live/test_api_live.py -v -s
LIVE_API_ANSWER_MODEL=<id> substitutes the answer model (a PLUMBING check only, used when the approved answer model is
unavailable; it is no evidence about the approved model's answer quality)."""
import os

import pytest
from fastapi.testclient import TestClient

from app.answering import AnswerService, FallbackMessages
from app.chat import ChatPipeline, RelevanceGate
from app.config import Settings
from app.ingestion.models import FAQRecord
from app.llm import GeminiInteractionsClient
from app.main import create_app
from app.retrieval import BM25Index, FAQVectorStore, HybridRetriever, ensure_indexes
from app.sessions import SessionManager
from app.understanding import QueryUnderstandingService
from tests.live.guard import GuardedClient

pytestmark = pytest.mark.live
KB = [
    FAQRecord(faq_id="K00", query="Which kettles do you sell?", answer="We sell the Brewmate K200 and the Brewmate K350."),
    FAQRecord(faq_id="K01", query="What is the warranty on the Brewmate K200 kettle?", answer="The Brewmate K200 comes with a 2-year warranty from the date of purchase."),
    FAQRecord(faq_id="K02", query="How much does the Brewmate K350 cost?", answer="The Brewmate K350 is priced at ₹2,299, including all taxes."),
    FAQRecord(faq_id="K03", query="How long does delivery take?", answer="Delivery takes 3 to 5 working days in metro cities and 7 to 10 working days elsewhere."),
    FAQRecord(faq_id="K04", query="Can I return a product?", answer="Products can be returned within 14 days of delivery if they are unused and in the original packaging."),
]


@pytest.fixture(scope="module")
def client(embedder, tmp_path_factory):
    s = Settings()
    if os.environ.get("RUN_LIVE_GEMINI") != "1" or s.gemini_api_key is None or not s.gemini_normalizer_model or not s.gemini_answer_model:
        pytest.skip("needs RUN_LIVE_GEMINI=1, GEMINI_API_KEY and both model ids")
    base = tmp_path_factory.mktemp("live_api")
    store = FAQVectorStore(base / "chroma", "live_api")
    ensure_indexes(KB, store, embedder, base / "bm25.json")
    retriever = HybridRetriever(store, BM25Index.load(base / "bm25.json"), embedder)
    inner = GeminiInteractionsClient(s.gemini_api_key.get_secret_value(), timeout_seconds=s.gemini_timeout_seconds, max_attempts=1, deadline_seconds=s.gemini_deadline_seconds)
    guarded = GuardedClient(inner)                                    # blocks real FAQ text and the company name before sending
    fallbacks = FallbackMessages()
    pipeline = ChatPipeline(
        sessions=SessionManager(), retriever=retriever, gate=RelevanceGate(s.relevance_max_distance), fallbacks=fallbacks, max_evidence=s.answer_max_evidence,
        understanding=QueryUnderstandingService(guarded, model=s.gemini_normalizer_model, thinking_level=s.gemini_normalizer_thinking_level),
        answers=AnswerService(guarded, model=os.environ.get("LIVE_API_ANSWER_MODEL") or s.gemini_answer_model, thinking_level=s.gemini_answer_thinking_level, fallbacks=fallbacks, faq_content_allowed=True),
    )
    return TestClient(create_app(s, pipeline), raise_server_exceptions=False)


def test_question_then_follow_up_then_unrelated_question(client):
    first = client.post("/api/v1/chat", json={"message": "Which kettles do you sell?"})
    assert first.status_code == 200, first.text
    a = first.json()
    print("\n1)", a["status"], a["faq_ids"], "|", a["answer"])
    assert a["status"] == "answered" and "K00" in a["faq_ids"] and "K200" in a["answer"] and "K350" in a["answer"]

    second = client.post("/api/v1/chat", json={"message": "What is the price of the second one?", "session_id": a["session_id"]})
    assert second.status_code == 200, second.text
    b = second.json()
    print("2)", b["status"], b["faq_ids"], "|", b["answer"])
    assert b["session_id"] == a["session_id"] and b["status"] == "answered" and "K02" in b["faq_ids"] and "2,299" in b["answer"].replace("₹ ", "₹")

    third = client.post("/api/v1/chat", json={"message": "What is the weather in Hyderabad today?", "session_id": a["session_id"]})
    assert third.status_code == 200, third.text
    c = third.json()
    print("3)", c["status"], c["faq_ids"], "|", c["answer"][:80])
    assert c["status"] == "fallback" and c["faq_ids"] == [] and c["answer"] == FallbackMessages().get("fallback", "English")
