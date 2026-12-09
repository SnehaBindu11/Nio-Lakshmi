"""The REAL build_pipeline (real MiniLM + persisted invented indexes + SDK client construction, no network)."""
import logging

import pytest
from fastapi.testclient import TestClient

from app.answering import FallbackConfigError
from app.chat.factory import build_pipeline
from app.config import Settings
from app.ingestion.models import FAQRecord
from app.ingestion.snapshot import Snapshot, write_snapshot
from app.llm import LLMConfigurationError
from app.main import create_app
from app.retrieval import FAQVectorStore, IndexNotReadyError, ensure_indexes

KB = [FAQRecord(faq_id="S01", query="How do I reset my account password?", answer="Use the reset link on the sign-in page."),
      FAQRecord(faq_id="S03", query="How long does shipping take?", answer="Shipping takes 3 to 5 working days.")]


@pytest.fixture(scope="module")
def built(embedder, tmp_path_factory):
    base = tmp_path_factory.mktemp("factory")
    store = FAQVectorStore(base / "chroma", "factory_test")
    ensure_indexes(KB, store, embedder, base / "bm25.json")
    return base


def settings(base, **kw):
    values = dict(
        gemini_api_key="AIza-FAKE-KEY-for-tests-0123456789abcdef", gemini_normalizer_model="gemini-3.5-flash-lite", gemini_answer_model="gemini-3.8-flash",
        chroma_persist_directory=str(base / "chroma"), chroma_collection_name="factory_test", bm25_index_path=str(base / "bm25.json"),
        faq_snapshot_path=str(base / "snapshot.json"),
    )
    values.update(kw)
    return Settings(**values)


def test_the_real_pipeline_builds_from_settings_and_uses_them(built):
    s = settings(built, relevance_max_distance=0.5, answer_max_evidence=2, max_conversation_turns=4)
    p = build_pipeline(s)
    assert p.gate.max_distance == 0.5 and p.max_evidence == 2
    assert p.retriever.fingerprint and p.retriever.top_k == 10
    sid = p.sessions.resolve(None).session_id
    for i in range(6):
        p.sessions.record_turn(sid, user=f"u{i}", assistant="a")
    assert len(p.sessions.history(sid)) == 4                                   # window from MAX_CONVERSATION_TURNS


def test_the_privacy_switch_flows_from_settings_into_the_answer_service(built, caplog):
    caplog.set_level(logging.WARNING, logger="nio.startup")
    closed = build_pipeline(settings(built))
    assert closed.answers._allowed is False and "will NOT be sent" in caplog.text
    assert build_pipeline(settings(built, gemini_paid_tier_confirmed=True)).answers._allowed is True


def test_a_missing_key_models_or_indexes_fail_with_specific_errors(built, tmp_path):
    with pytest.raises(LLMConfigurationError, match="GEMINI_API_KEY"):
        build_pipeline(settings(built, gemini_api_key=None))
    with pytest.raises(LLMConfigurationError, match="GEMINI_NORMALIZER_MODEL"):
        build_pipeline(settings(built, gemini_normalizer_model=""))
    with pytest.raises(LLMConfigurationError, match="GEMINI_ANSWER_MODEL"):
        build_pipeline(settings(built, gemini_answer_model=""))
    with pytest.raises(IndexNotReadyError):
        build_pipeline(settings(built, chroma_persist_directory=str(tmp_path / "empty")))
    with pytest.raises(FallbackConfigError):
        build_pipeline(settings(built, fallback_messages_path=str(tmp_path / "missing.json")))


def test_a_stale_index_is_reported_at_startup(built, caplog):
    snapshot_path = built / "snapshot.json"
    changed = KB + [FAQRecord(faq_id="S99", query="A brand new question?", answer="New.")]
    write_snapshot(snapshot_path, Snapshot(source_file="x.xlsx", source_sha256="0" * 64, ingested_at="now", record_count=3, records=changed))
    caplog.set_level(logging.WARNING, logger="nio.startup")
    build_pipeline(settings(built))
    assert "does not match the current FAQ snapshot" in caplog.text
    snapshot_path.unlink()


def test_the_app_lifespan_builds_the_pipeline_and_reports_ready(built):
    with TestClient(create_app(settings(built)), raise_server_exceptions=False) as c:
        assert c.get("/health").json()["ready"] is True
        assert c.post("/api/v1/sessions/reset", json={}).status_code == 200      # a real session manager answers


def test_the_app_stays_up_but_not_ready_when_the_indexes_are_missing(tmp_path, built):
    with TestClient(create_app(settings(built, chroma_persist_directory=str(tmp_path / "none"))), raise_server_exceptions=False) as c:
        assert c.get("/health").json()["ready"] is False
        assert c.post("/api/v1/chat", json={"message": "hi"}).json()["error_code"] == "service_unavailable"
