import numpy as np
import pytest

from app.ingestion.models import FAQRecord
from app.retrieval import (
    IndexBuildError, IndexNotReadyError, ensure_index, records_fingerprint,
)
from app.retrieval.vector_store import FAQVectorStore


class SpyEmbedder:
    """Wraps the real embedder and counts calls (used to prove no needless re-embedding)."""

    def __init__(self, real, fail_on_call: int | None = None):
        self._real, self.calls, self.fail_on_call = real, 0, fail_on_call
        self.model_name, self.revision, self.dimension = real.model_name, real.revision, real.dimension

    def embed_texts(self, texts):
        self.calls += 1
        if self.fail_on_call == self.calls:
            raise RuntimeError("simulated embedding failure")
        return self._real.embed_texts(texts)


def build(store, records, embedder, **kw):
    return store.build(records, records_fingerprint(records), embedder, **kw)


def search(store, embedder, text, k=10):
    return store.search(embedder.embed_texts([text])[0], k)


def collection_names(store):
    return sorted(c.name for c in store._get_client().list_collections())


# ---------- build & search ----------
def test_build_reports_index_info(store, embedder, faq_records):
    info = build(store, faq_records, embedder)
    assert (info.record_count, info.dimension, info.space) == (8, 384, "cosine")
    assert info.embedding_model == embedder.model_name and info.embedding_revision == embedder.revision
    assert info.fingerprint == records_fingerprint(faq_records)
    assert collection_names(store) == ["faq_test"]  # no temp/previous collections left behind


@pytest.mark.parametrize("query,expected", [
    ("I forgot my password, how can I get back into my account?", "S01"),
    ("Which ways can I pay?", "S02"),
    ("How many days until my parcel arrives?", "S03"),
    ("Can I send an item back for a refund?", "S04"),
    ("When are you open?", "S05"),
    ("Where is my order right now?", "S08"),
    ("Can I follow my parcel online?", "S08"),
])
def test_paraphrased_questions_retrieve_the_right_faq(store, embedder, faq_records, query, expected):
    build(store, faq_records, embedder)
    hits = search(store, embedder, query)
    assert hits[0].faq_id == expected
    assert expected in [h.faq_id for h in hits[:3]]


def test_known_semantic_limitation_correct_faq_is_in_candidates_but_not_always_rank_one(store, embedder, faq_records):
    """Observed with the real model: 'package' is closer to the shipping FAQ (S03) than to
    'How can I track my order?' (S08). The right FAQ is still rank 2, so it stays in the top-10
    candidates. This is why the design retrieves 10 candidates and combines BM25 + RRF (Phase 4) and
    why a relevance gate must be calibrated on real data rather than trusting rank 1."""
    build(store, faq_records, embedder)
    ids = [h.faq_id for h in search(store, embedder, "Where is my package right now?")]
    assert "S08" in ids[:3]


def test_exact_question_has_near_zero_distance(store, embedder, faq_records):
    build(store, faq_records, embedder)
    top = search(store, embedder, "How long does shipping take?")[0]
    assert top.faq_id == "S03" and top.distance == pytest.approx(0.0, abs=1e-3)
    assert top.similarity == pytest.approx(1.0, abs=1e-3)


def test_results_are_ranked_and_distances_ascending(store, embedder, faq_records):
    build(store, faq_records, embedder)
    hits = search(store, embedder, "delivery time")
    assert [h.rank for h in hits] == list(range(1, len(hits) + 1))
    assert [h.distance for h in hits] == sorted(h.distance for h in hits)
    assert all(0.0 <= h.distance <= 2.0 for h in hits)
    assert all(h.similarity == pytest.approx(1 - h.distance) for h in hits)


def test_original_question_and_answer_are_returned_unchanged(store, embedder, faq_records):
    build(store, faq_records, embedder)
    by_id = {h.faq_id: h for h in search(store, embedder, "anything at all", 10)}
    for rec in faq_records:
        assert by_id[rec.faq_id].question == rec.query
        assert by_id[rec.faq_id].answer == rec.answer  # includes newline, ₹, % and a 5000-char answer


def test_top_k_is_capped_by_k_and_by_index_size(store, embedder, faq_records):
    build(store, faq_records, embedder)
    assert len(search(store, embedder, "x", 3)) == 3
    assert len(search(store, embedder, "x", 10)) == 8  # only 8 FAQs exist
    assert len(search(store, embedder, "x", 100)) == 8


def test_up_to_ten_candidates_with_larger_index(store, embedder):
    records = [FAQRecord(faq_id=f"G{i:02d}", query=f"Synthetic generic question number {i}?", answer=f"a{i}") for i in range(25)]
    build(store, records, embedder, batch_size=7)  # several batches
    assert len(search(store, embedder, "Synthetic generic question number 3?", 10)) == 10
    assert store.info().record_count == 25


def test_invalid_search_inputs(store, embedder, faq_records):
    build(store, faq_records, embedder)
    with pytest.raises(ValueError):
        store.search(np.zeros(384), 0)
    with pytest.raises(ValueError):
        store.search(np.zeros(10), 5)  # wrong dimension


def test_search_without_index_raises(store, embedder):
    with pytest.raises(IndexNotReadyError):
        search(store, embedder, "anything")
    assert store.info() is None


# ---------- persistence ----------
def test_index_persists_and_reloads_in_a_new_store_instance(tmp_path, embedder, faq_records):
    s1 = FAQVectorStore(tmp_path / "c", "faq_test")
    build(s1, faq_records, embedder)
    before = search(s1, embedder, "How can I pay?")
    del s1
    s2 = FAQVectorStore(tmp_path / "c", "faq_test")  # fresh client, same directory
    assert s2.info().record_count == 8 and s2.is_current(records_fingerprint(faq_records), embedder)
    after = search(s2, embedder, "How can I pay?")
    assert [h.model_dump() for h in after] == [h.model_dump() for h in before]


# ---------- re-indexing: updates, duplicates, idempotency ----------
def test_rebuild_with_same_data_does_not_duplicate(store, embedder, faq_records):
    build(store, faq_records, embedder)
    build(store, faq_records, embedder)
    build(store, faq_records, embedder)
    assert store.info().record_count == 8
    assert sorted(h.faq_id for h in search(store, embedder, "x")) == sorted(r.faq_id for r in faq_records)
    assert collection_names(store) == ["faq_test"]


def test_updated_records_replace_old_content_added_removed_modified(store, embedder, faq_records):
    build(store, faq_records, embedder)
    updated = [r for r in faq_records if r.faq_id != "S07"]  # removed
    updated[1] = FAQRecord(faq_id="S02", query="What payment methods are accepted?", answer="CHANGED ANSWER")  # modified
    updated.append(FAQRecord(faq_id="S09", query="Do you offer gift wrapping?", answer="Synthetic: yes."))  # added
    info = build(store, updated, embedder)
    assert info.record_count == 8 and info.fingerprint == records_fingerprint(updated)
    hits = {h.faq_id: h for h in search(store, embedder, "gift wrapping", 10)}
    assert "S07" not in hits and hits["S02"].answer == "CHANGED ANSWER"
    assert search(store, embedder, "Do you offer gift wrapping?")[0].faq_id == "S09"


def test_duplicate_faqids_are_refused_before_touching_the_index(store, embedder, faq_records):
    build(store, faq_records, embedder)
    dup = faq_records + [FAQRecord(faq_id="S01", query="duplicate?", answer="x")]
    with pytest.raises(IndexBuildError, match="Duplicate"):
        build(store, dup, embedder)
    assert store.info().record_count == 8 and store.info().fingerprint == records_fingerprint(faq_records)


def test_zero_records_refused(store, embedder):
    with pytest.raises(IndexBuildError):
        build(store, [], embedder)
    assert store.info() is None


# ---------- failure protection ----------
def test_failed_embedding_midway_keeps_previous_index(store, embedder, faq_records):
    build(store, faq_records, embedder)
    before = [h.model_dump() for h in search(store, embedder, "reset password")]
    changed = [FAQRecord(faq_id=f"N{i}", query=f"New synthetic question {i}?", answer="n") for i in range(20)]
    with pytest.raises(RuntimeError, match="simulated"):
        build(store, changed, SpyEmbedder(embedder, fail_on_call=2), batch_size=5)
    assert store.info().fingerprint == records_fingerprint(faq_records)
    assert [h.model_dump() for h in search(store, embedder, "reset password")] == before
    assert collection_names(store) == ["faq_test"]  # half-built collection cleaned up


def test_failure_on_first_ever_build_leaves_no_index(store, embedder, faq_records):
    with pytest.raises(RuntimeError):
        build(store, faq_records, SpyEmbedder(embedder, fail_on_call=1))
    assert store.info() is None and collection_names(store) == []


def test_wrong_shape_from_embedder_is_rejected(store, embedder, faq_records):
    class Bad(SpyEmbedder):
        def embed_texts(self, texts):
            return np.zeros((len(texts), 10), dtype=np.float32)

    with pytest.raises(IndexBuildError, match="shape"):
        build(store, faq_records, Bad(embedder))
    assert store.info() is None


def test_failed_swap_restores_previous_index(store, embedder, faq_records, monkeypatch):
    build(store, faq_records, embedder)
    new = [FAQRecord(faq_id="Z1", query="Replacement question?", answer="z")]
    from chromadb.api.models.Collection import Collection

    original_modify = Collection.modify

    def flaky_modify(self, *a, **kw):
        if kw.get("name") == "faq_test" and self.name == "faq_test__building":
            raise RuntimeError("simulated swap failure")
        return original_modify(self, *a, **kw)

    monkeypatch.setattr(Collection, "modify", flaky_modify)
    with pytest.raises(RuntimeError, match="swap"):
        build(store, new, embedder)
    monkeypatch.undo()
    assert store.info().record_count == 8 and store.info().fingerprint == records_fingerprint(faq_records)
    assert collection_names(store) == ["faq_test"]


def test_stale_building_collection_from_crash_is_replaced(store, embedder, faq_records):
    client = store._get_client()
    client.create_collection("faq_test__building", embedding_function=None)
    build(store, faq_records, embedder)
    assert collection_names(store) == ["faq_test"] and store.info().record_count == 8


# ---------- ensure_index ----------
def test_ensure_index_builds_then_is_up_to_date_without_re_embedding(store, embedder, faq_records):
    spy = SpyEmbedder(embedder)
    assert ensure_index(faq_records, store, spy).action == "built"
    calls_after_build = spy.calls
    assert ensure_index(faq_records, store, spy).action == "up_to_date"
    assert spy.calls == calls_after_build  # nothing re-embedded


def test_ensure_index_rebuilds_when_content_changes_or_forced(store, embedder, faq_records):
    ensure_index(faq_records, store, embedder)
    changed = faq_records[:-1] + [FAQRecord(faq_id="S08", query=faq_records[-1].query, answer="different")]
    assert ensure_index(changed, store, embedder).action == "built"
    assert ensure_index(changed, store, embedder, force=True).action == "built"
    assert store.info().record_count == 8


def test_ensure_index_rebuilds_when_model_revision_differs(store, embedder, faq_records):
    ensure_index(faq_records, store, embedder)
    other = SpyEmbedder(embedder)
    other.revision = "f" * 40
    assert ensure_index(faq_records, store, other).action == "built"
    assert store.info().embedding_revision == "f" * 40


def test_fingerprint_is_stable_and_content_sensitive(faq_records):
    assert records_fingerprint(faq_records) == records_fingerprint(list(faq_records))
    altered = [faq_records[0].model_copy(update={"answer": faq_records[0].answer + "."})] + faq_records[1:]
    assert records_fingerprint(altered) != records_fingerprint(faq_records)
