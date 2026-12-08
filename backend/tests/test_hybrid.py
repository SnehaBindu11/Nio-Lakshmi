import json
import os

import pytest

from app.retrieval.text import TOKENIZER_ID
from app.config import Settings
from app.ingestion.models import FAQRecord
from app.retrieval import (
    BM25Index, FAQVectorStore, HybridRetriever, IndexNotReadyError, ensure_indexes, load_hybrid_retriever,
)


class SpyEmbedder:
    def __init__(self, real):
        self._real, self.calls = real, 0
        self.model_name, self.revision, self.dimension = real.model_name, real.revision, real.dimension

    def embed_texts(self, texts):
        self.calls += 1
        return self._real.embed_texts(texts)


@pytest.fixture
def paths(tmp_path):
    return tmp_path / "chroma", tmp_path / "bm25.json"


@pytest.fixture
def retriever(paths, embedder, faq_records):
    chroma_dir, bm25_path = paths
    store = FAQVectorStore(chroma_dir, "hybrid_test")
    ensure_indexes(faq_records, store, embedder, bm25_path)
    return HybridRetriever(store, BM25Index.load(bm25_path), embedder, rrf_k=60, top_k=10)


# ---------------- retrieval behaviour ----------------
def test_semantic_miss_stays_in_the_top_candidates_but_hybrid_does_not_magically_fix_it(retriever):
    """'Where is my package right now?' shares no content word with 'How can I track my order?'.
    Keyword search therefore adds nothing here, the fused order equals the semantic order, and the correct
    FAQ (S08) is still only rank 2. Hybrid retrieval widens recall; it does not guarantee rank 1."""
    r = retriever.retrieve("Where is my package right now?")
    assert r.keyword == []
    assert [c.faq_id for c in r.fused] == [c.faq_id for c in r.semantic]
    assert "S08" in [c.faq_id for c in r.fused][:3]


def test_function_words_alone_do_not_create_keyword_evidence(retriever):
    r = retriever.retrieve("How can I pay?")   # shares only 'how/can/i' with the tracking FAQ
    assert r.keyword == []
    assert r.fused[0].faq_id == "S02"


def test_keyword_evidence_is_combined_with_semantic_evidence(retriever):
    r = retriever.retrieve("Is there a discount for students?")
    top = r.fused[0]
    assert top.faq_id == "S07" and top.sources == ["semantic", "keyword"]
    assert top.rrf_score > 1 / 61


def test_result_exposes_all_three_lists_for_inspection(retriever):
    r = retriever.retrieve("How can I pay?")
    assert r.query == "How can I pay?"
    assert 1 <= len(r.semantic) <= 10 and len(r.keyword) <= 10
    assert len(r.fused) == len({c.faq_id for c in r.semantic} | {c.faq_id for c in r.keyword})
    assert r.fused[0].faq_id == "S02"
    scores = [c.rrf_score for c in r.fused]
    assert scores == sorted(scores, reverse=True)


def test_no_keyword_overlap_falls_back_to_semantic_order(retriever):
    r = retriever.retrieve("zzzqqq")
    assert r.keyword == [] and r.fused
    assert [c.faq_id for c in r.fused] == [c.faq_id for c in r.semantic]
    assert all(c.sources == ["semantic"] for c in r.fused)


def test_semantic_only_gibberish_never_invents_records(retriever, faq_records):
    r = retriever.retrieve("qwerty uiop")
    known = {x.faq_id: x for x in faq_records}
    for c in r.fused:
        assert (c.question, c.answer) == (known[c.faq_id].query, known[c.faq_id].answer)


def test_original_answers_preserved_through_the_whole_pipeline(retriever, faq_records):
    r = retriever.retrieve("How long does shipping take?")
    top = r.fused[0]
    assert top.faq_id == "S03"
    assert top.answer == next(x.answer for x in faq_records if x.faq_id == "S03")  # newline, ₹ and % intact


def test_candidates_limited_to_ten_per_list_and_twenty_fused(paths, embedder):
    chroma_dir, bm25_path = paths
    records = [FAQRecord(faq_id=f"G{i:02d}", query=f"Synthetic generic question number {i} about topic{i}?", answer="a") for i in range(40)]
    store = FAQVectorStore(chroma_dir, "hybrid_big")
    ensure_indexes(records, store, embedder, bm25_path)
    r = HybridRetriever(store, BM25Index.load(bm25_path), embedder).retrieve("synthetic generic question")
    assert len(r.semantic) == 10 and len(r.keyword) == 10 and 10 <= len(r.fused) <= 20


@pytest.mark.parametrize("bad", ["", "   ", "\n"])
def test_empty_query_rejected(retriever, bad):
    with pytest.raises(ValueError):
        retriever.retrieve(bad)


def test_retrieval_never_rebuilds_or_re_embeds_the_index(paths, embedder, faq_records, monkeypatch):
    chroma_dir, bm25_path = paths
    store = FAQVectorStore(chroma_dir, "hybrid_test")
    ensure_indexes(faq_records, store, embedder, bm25_path)
    spy = SpyEmbedder(embedder)
    r = HybridRetriever(store, BM25Index.load(bm25_path), spy)

    def forbidden(*a, **k):
        raise AssertionError("index rebuilt during retrieval")

    monkeypatch.setattr(FAQVectorStore, "build", forbidden)
    monkeypatch.setattr(BM25Index, "build", forbidden)
    before = os.stat(bm25_path).st_mtime_ns
    for q in ("password reset", "refund", "opening hours"):
        r.retrieve(q)
    assert spy.calls == 3  # exactly one query embedding per retrieval
    assert os.stat(bm25_path).st_mtime_ns == before


# ---------------- consistency between the two indexes ----------------
def test_retriever_refuses_indexes_built_from_different_content(paths, embedder, faq_records):
    chroma_dir, bm25_path = paths
    store = FAQVectorStore(chroma_dir, "hybrid_test")
    ensure_indexes(faq_records, store, embedder, bm25_path)
    BM25Index.build(faq_records[:-1]).save(bm25_path)   # BM25 now reflects different FAQ content
    with pytest.raises(IndexNotReadyError, match="not built from the same"):
        HybridRetriever(store, BM25Index.load(bm25_path), embedder)


def test_retriever_refuses_different_embedding_revision(paths, embedder, faq_records):
    chroma_dir, bm25_path = paths
    store = FAQVectorStore(chroma_dir, "hybrid_test")
    ensure_indexes(faq_records, store, embedder, bm25_path)
    other = SpyEmbedder(embedder)
    other.revision = "e" * 40
    with pytest.raises(IndexNotReadyError):
        HybridRetriever(store, BM25Index.load(bm25_path), other)


def settings_for(paths, collection="hybrid_cfg"):
    chroma_dir, bm25_path = paths
    return Settings(chroma_persist_directory=str(chroma_dir), chroma_collection_name=collection, bm25_index_path=str(bm25_path))


def test_load_hybrid_retriever_from_settings(paths, embedder, faq_records):
    s = settings_for(paths)
    ensure_indexes(faq_records, FAQVectorStore(s.chroma_directory, s.chroma_collection_name), embedder, s.bm25_index_file)
    r = load_hybrid_retriever(s, embedder)
    assert r.rrf_k == 60 and r.top_k == 10
    assert r.retrieve("student discount").fused[0].faq_id == "S07"


def test_load_hybrid_retriever_reports_missing_indexes(paths, embedder, faq_records):
    s = settings_for(paths)
    with pytest.raises(IndexNotReadyError, match="ChromaDB"):
        load_hybrid_retriever(s, embedder)
    from app.retrieval import ensure_index
    ensure_index(faq_records, FAQVectorStore(s.chroma_directory, s.chroma_collection_name), embedder)  # chroma only
    with pytest.raises(IndexNotReadyError, match="BM25"):
        load_hybrid_retriever(s, embedder)


# ---------------- ensure_indexes ----------------
def test_ensure_indexes_builds_both_then_is_idempotent(paths, embedder, faq_records):
    chroma_dir, bm25_path = paths
    store = FAQVectorStore(chroma_dir, "ens_test")
    spy = SpyEmbedder(embedder)
    first = ensure_indexes(faq_records, store, spy, bm25_path)
    assert (first.chroma.action, first.bm25.action) == ("built", "built")
    calls, mtime = spy.calls, os.stat(bm25_path).st_mtime_ns
    second = ensure_indexes(faq_records, store, spy, bm25_path)
    assert (second.chroma.action, second.bm25.action) == ("up_to_date", "up_to_date")
    assert spy.calls == calls and os.stat(bm25_path).st_mtime_ns == mtime


def test_missing_or_corrupt_bm25_is_rebuilt_without_touching_chroma(paths, embedder, faq_records):
    chroma_dir, bm25_path = paths
    store = FAQVectorStore(chroma_dir, "ens_test")
    ensure_indexes(faq_records, store, embedder, bm25_path)
    bm25_path.unlink()
    out = ensure_indexes(faq_records, store, embedder, bm25_path)
    assert (out.chroma.action, out.bm25.action) == ("up_to_date", "built")
    bm25_path.write_text("{ broken")
    out = ensure_indexes(faq_records, store, embedder, bm25_path)
    assert (out.chroma.action, out.bm25.action) == ("up_to_date", "built")
    assert BM25Index.load(bm25_path).fingerprint == out.bm25.info.fingerprint


def test_changed_faq_content_rebuilds_both_and_old_content_disappears(paths, embedder, faq_records):
    chroma_dir, bm25_path = paths
    store = FAQVectorStore(chroma_dir, "ens_test")
    ensure_indexes(faq_records, store, embedder, bm25_path)
    updated = [r for r in faq_records if r.faq_id != "S07"] + [FAQRecord(faq_id="S09", query="Do you offer gift wrapping?", answer="Synthetic: yes.")]
    out = ensure_indexes(updated, store, embedder, bm25_path)
    assert (out.chroma.action, out.bm25.action) == ("built", "built")
    r = HybridRetriever(store, BM25Index.load(bm25_path), embedder).retrieve("gift wrapping")
    assert r.fused[0].faq_id == "S09" and "S07" not in {c.faq_id for c in r.fused}


def test_force_rebuilds_both(paths, embedder, faq_records):
    chroma_dir, bm25_path = paths
    store = FAQVectorStore(chroma_dir, "ens_test")
    ensure_indexes(faq_records, store, embedder, bm25_path)
    out = ensure_indexes(faq_records, store, embedder, bm25_path, force=True)
    assert (out.chroma.action, out.bm25.action) == ("built", "built")


def test_chroma_failure_leaves_existing_bm25_file_untouched(paths, embedder, faq_records):
    chroma_dir, bm25_path = paths
    store = FAQVectorStore(chroma_dir, "ens_test")
    ensure_indexes(faq_records, store, embedder, bm25_path)
    before = bm25_path.read_bytes()

    class Failing(SpyEmbedder):
        def embed_texts(self, texts):
            raise RuntimeError("simulated embedding failure")

    new = faq_records[:3] + [FAQRecord(faq_id="N1", query="A brand new question?", answer="n")]
    with pytest.raises(RuntimeError):
        ensure_indexes(new, store, Failing(embedder), bm25_path)
    assert bm25_path.read_bytes() == before
    # the inconsistency would be caught by the retriever until ingestion is re-run
    with pytest.raises(IndexNotReadyError):
        BM25Index.load(bm25_path) and HybridRetriever(store, BM25Index.build(new), embedder)


def test_bm25_file_is_valid_json_with_fingerprint(paths, embedder, faq_records):
    chroma_dir, bm25_path = paths
    ensure_indexes(faq_records, FAQVectorStore(chroma_dir, "ens_test"), embedder, bm25_path)
    data = json.loads(bm25_path.read_text(encoding="utf-8"))
    assert data["tokenizer"] == TOKENIZER_ID and len(data["documents"]) == 8
