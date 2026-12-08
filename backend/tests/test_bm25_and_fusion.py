import json

import pytest

from app.retrieval.text import TOKENIZER_ID

from app.ingestion.models import FAQRecord
from app.retrieval import (
    BM25Index, FusedCandidate, IndexBuildError, IndexNotReadyError, InconsistentResultsError,
    KeywordCandidate, SemanticCandidate, reciprocal_rank_fusion, records_fingerprint, tokenize,
)


def rec(i, q, a="ans"):
    return FAQRecord(faq_id=i, query=q, answer=a)


def sem(i, rank, q="q", a="a", d=0.3):
    return SemanticCandidate(faq_id=i, question=q, answer=a, distance=d, similarity=1 - d, rank=rank)


def kw(i, rank, q="q", a="a", s=1.0):
    return KeywordCandidate(faq_id=i, question=q, answer=a, bm25_score=s, rank=rank, matched_terms=["x"])


# ------------------------------ tokenizer ------------------------------
def test_tokenizer_lowercases_and_keeps_numbers_and_abbreviations():
    assert tokenize("Why do you charge ₹49 for SKU registration?") == ["charge", "49", "sku", "registration"]
    assert tokenize("How is MRP calculated? (1/3/6/12 months)") == ["mrp", "calculated", "1", "3", "6", "12", "months"]
    assert tokenize("") == [] and tokenize("?!  ...") == []


def test_function_words_are_dropped_but_negations_and_numbers_are_kept():
    assert tokenize("How can I pay?") == ["pay"]
    assert tokenize("Is it NOT allowed? What is 0 and 100%") == ["not", "allowed", "0", "100"]
    assert tokenize("What is the") == []


def test_tokenizer_handles_non_latin_scripts():
    assert tokenize("మీ దగ్గర ప్రొడక్ట్స్") != [] and tokenize("आपके पास") != []


# ------------------------------ BM25 ------------------------------
@pytest.fixture
def faqs():
    return [
        rec("A", "What accessories are included with a Premium Kettle?", "ans A"),
        rec("B", "How is MRP calculated?", "ans B"),
        rec("C", "What accessories are included with each type of kettle?", "ans C"),
        rec("D", "Is the delivery fee of 49 refundable?", "ans D"),
        rec("E", "Who are our suppliers?", "ans E"),
        rec("F", "Can I pick up orders on weekends?", "ans F"),
    ]


def test_exact_keyword_match_ranks_first(faqs):
    hits = BM25Index.build(faqs).search("MRP")
    assert [h.faq_id for h in hits] == ["B"] and hits[0].rank == 1 and hits[0].matched_terms == ["mrp"]


def test_number_is_a_searchable_keyword(faqs):
    assert BM25Index.build(faqs).search("49")[0].faq_id == "D"


def test_partial_keyword_match_returns_all_sharing_a_word_best_first(faqs):
    hits = BM25Index.build(faqs).search("premium kettle accessories")
    ids = [h.faq_id for h in hits]
    assert ids[0] == "A"                      # shares the most (and rarest) words
    assert set(ids) == {"A", "C"}             # others share no word with the query
    assert [h.rank for h in hits] == [1, 2] and hits[0].bm25_score > hits[1].bm25_score


def test_no_overlap_returns_nothing_not_zero_score_filler(faqs):
    idx = BM25Index.build(faqs)
    assert idx.search("weather in hyderabad") == []
    assert idx.search("") == [] and idx.search("???") == []


def test_matches_survive_even_when_bm25_score_is_zero_or_negative():
    """rank-bm25 gives 0/negative scores for matching terms on tiny corpora. They must still be returned."""
    one = BM25Index.build([rec("X", "alpha beta")])
    assert [h.faq_id for h in one.search("alpha")] == ["X"]
    two = BM25Index.build([rec("X", "alpha beta"), rec("Y", "gamma")])
    assert [h.faq_id for h in two.search("alpha")] == ["X"]


def test_top_k_limit_and_deterministic_tie_order():
    docs = [rec(f"D{i}", "same words here") for i in range(15)]
    hits = BM25Index.build(docs).search("same words", 10)
    assert len(hits) == 10 and [h.faq_id for h in hits] == [f"D{i}" for i in range(10)]
    with pytest.raises(ValueError):
        BM25Index.build(docs).search("same", 0)


def test_original_question_and_answer_preserved(faqs):
    hit = BM25Index.build(faqs).search("suppliers")[0]
    assert (hit.question, hit.answer) == ("Who are our suppliers?", "ans E")


def test_build_rejects_bad_corpora():
    with pytest.raises(IndexBuildError):
        BM25Index.build([])
    with pytest.raises(IndexBuildError, match="Duplicate"):
        BM25Index.build([rec("A", "x y"), rec("A", "z")])
    with pytest.raises(IndexBuildError, match="searchable"):
        BM25Index.build([rec("A", "???"), rec("B", "!!")])


def test_faq_with_no_searchable_words_is_allowed_alongside_others():
    idx = BM25Index.build([rec("A", "???"), rec("B", "real words")])
    assert [h.faq_id for h in idx.search("words")] == ["B"]


def test_save_and_load_round_trip(tmp_path, faqs):
    path = tmp_path / "sub" / "bm25.json"
    built = BM25Index.build(faqs)
    built.save(path)
    loaded = BM25Index.load(path)
    assert loaded.fingerprint == records_fingerprint(faqs) == built.fingerprint
    q = "documents required business loan"
    assert [h.model_dump() for h in loaded.search(q)] == [h.model_dump() for h in built.search(q)]
    assert loaded.info().document_count == 6 and loaded.info().tokenizer == TOKENIZER_ID
    assert not list(path.parent.glob("*.tmp"))


def test_persisted_text_is_exact_and_unicode_unescaped(tmp_path):
    path = tmp_path / "b.json"
    answer = "  ₹1,50,000\nతెలుగు  "
    BM25Index.build([rec("A", "question words", answer)]).save(path)
    assert "తెలుగు" in path.read_text(encoding="utf-8")
    assert BM25Index.load(path).search("question")[0].answer == answer


def test_load_rejects_missing_corrupt_tampered_and_outdated(tmp_path, faqs):
    path = tmp_path / "b.json"
    with pytest.raises(IndexNotReadyError):
        BM25Index.load(path)
    path.write_text("{ not json")
    with pytest.raises(IndexNotReadyError, match="unreadable"):
        BM25Index.load(path)
    BM25Index.build(faqs).save(path)
    good = json.loads(path.read_text())

    tampered = json.loads(json.dumps(good)); tampered["documents"][0]["answer"] = "TAMPERED"
    path.write_text(json.dumps(tampered))
    with pytest.raises(IndexNotReadyError, match="integrity"):
        BM25Index.load(path)

    drift = json.loads(json.dumps(good)); drift["documents"][0]["tokens"] = ["wrong"]
    path.write_text(json.dumps(drift))
    with pytest.raises(IndexNotReadyError, match="tokens"):
        BM25Index.load(path)

    for field, value in (("tokenizer", "other-v9"), ("format_version", 99)):
        old = json.loads(json.dumps(good)); old[field] = value
        path.write_text(json.dumps(old))
        with pytest.raises(IndexNotReadyError):
            BM25Index.load(path)


# ------------------------------ RRF ------------------------------
def by_id(fused):
    return {c.faq_id: c for c in fused}


def test_rrf_formula_for_candidate_in_both_lists():
    fused = by_id(reciprocal_rank_fusion([sem("A", 1), sem("B", 2)], [kw("B", 1), kw("A", 2)], k=60))
    expected = 1 / 61 + 1 / 62
    assert fused["A"].rrf_score == pytest.approx(expected) and fused["B"].rrf_score == pytest.approx(expected)


def test_rrf_single_list_candidates_get_one_contribution():
    fused = by_id(reciprocal_rank_fusion([sem("S", 1)], [kw("X1", 1), kw("X2", 2), kw("K", 3)], k=60))
    assert fused["S"].rrf_score == pytest.approx(1 / 61) and fused["K"].rrf_score == pytest.approx(1 / 63)
    assert fused["S"].sources == ["semantic"] and fused["K"].sources == ["keyword"]
    assert fused["S"].bm25_rank is None and fused["K"].semantic_rank is None


def test_rrf_uses_k_60_by_default_and_k_changes_scores():
    assert reciprocal_rank_fusion([sem("A", 1)], [])[0].rrf_score == pytest.approx(1 / 61)
    assert reciprocal_rank_fusion([sem("A", 1)], [], k=10)[0].rrf_score == pytest.approx(1 / 11)
    with pytest.raises(ValueError):
        reciprocal_rank_fusion([], [], k=0)


def test_candidate_in_both_lists_beats_single_list_candidates():
    fused = reciprocal_rank_fusion([sem("S1", 1), sem("BOTH", 2)], [kw("K1", 1), kw("BOTH", 2)])
    assert fused[0].faq_id == "BOTH" and fused[0].sources == ["semantic", "keyword"]


def test_semantic_only_and_keyword_only_matches_both_survive():
    fused = reciprocal_rank_fusion([sem("S", 1)], [kw("K", 1)])
    assert {c.faq_id for c in fused} == {"S", "K"}


def test_exact_ties_are_broken_deterministically_semantic_first():
    for _ in range(5):
        fused = reciprocal_rank_fusion([sem("S", 1)], [kw("K", 1)])
        assert [c.faq_id for c in fused] == ["S", "K"]


def test_duplicate_faqids_within_a_list_count_once_using_best_position():
    fused = reciprocal_rank_fusion([sem("A", 1), sem("A", 2), sem("B", 3)], [kw("A", 1), kw("A", 2)])
    assert [c.faq_id for c in fused].count("A") == 1
    assert by_id(fused)["A"].rrf_score == pytest.approx(1 / 61 + 1 / 61)
    assert by_id(fused)["B"].semantic_rank == 3  # position in the original list is preserved


def test_empty_inputs():
    assert reciprocal_rank_fusion([], []) == []
    assert [c.faq_id for c in reciprocal_rank_fusion([sem("A", 1)], [])] == ["A"]
    assert [c.faq_id for c in reciprocal_rank_fusion([], [kw("A", 1)])] == ["A"]


def test_original_records_and_distance_preserved_in_fused_output():
    fused = reciprocal_rank_fusion(
        [sem("A", 1, q="Q?", a="Answer\nline", d=0.12)],
        [kw("Z", 1, q="Other?"), kw("A", 2, q="Q?", a="Answer\nline", s=4.5)],
    )
    fused = by_id(fused)["A"]
    assert (fused.question, fused.answer) == ("Q?", "Answer\nline")
    assert fused.semantic_distance == 0.12 and fused.bm25_score == 4.5 and (fused.semantic_rank, fused.bm25_rank) == (1, 2)


def test_inconsistent_text_between_lists_is_an_error():
    with pytest.raises(InconsistentResultsError):
        reciprocal_rank_fusion([sem("A", 1, a="one")], [kw("A", 1, a="two")])


def test_output_sorted_by_descending_rrf_score():
    fused = reciprocal_rank_fusion([sem(f"S{i}", i) for i in range(1, 6)], [kw(f"K{i}", i) for i in range(1, 6)])
    scores = [c.rrf_score for c in fused]
    assert scores == sorted(scores, reverse=True) and len(fused) == 10


def test_rrf_result_type():
    assert isinstance(reciprocal_rank_fusion([sem("A", 1)], [])[0], FusedCandidate)


def test_rank_comes_from_list_position_not_from_the_rank_attribute():
    fused = by_id(reciprocal_rank_fusion([sem("A", 99)], [kw("B", 99)]))
    assert fused["A"].semantic_rank == 1 and fused["B"].bm25_rank == 1
    assert fused["A"].rrf_score == pytest.approx(1 / 61)


def test_function_word_only_overlap_is_not_a_keyword_match():
    idx = BM25Index.build([rec("A", "How can I track my order?"), rec("B", "What payment methods are accepted?")])
    assert idx.search("How can I pay?") == []


def test_fusion_lifts_a_keyword_rank_one_that_semantic_ranked_eighth():
    """Pattern seen on the real FAQ: semantic rank 8 + keyword rank 1 ends up in the top 3 after RRF."""
    semantic = [sem(f"S{i}", i) for i in range(1, 8)] + [sem("TARGET", 8)]
    fused = reciprocal_rank_fusion(semantic, [kw("TARGET", 1)])
    assert [c.faq_id for c in fused].index("TARGET") <= 2
