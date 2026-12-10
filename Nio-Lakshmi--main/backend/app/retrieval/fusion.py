"""Reciprocal Rank Fusion of the semantic and keyword result lists.

RRF score = sum over the lists in which a FAQ appears of 1 / (k + rank), rank being 1-based.
The score is ONLY a way to order candidates. It is not a probability and not a relevance confidence;
whether any candidate is actually relevant is decided later by the (separately calibrated) relevance gate.
"""
from typing import Sequence

from pydantic import BaseModel, ConfigDict

from app.retrieval.bm25_index import KeywordCandidate
from app.retrieval.errors import InconsistentResultsError
from app.retrieval.models import SemanticCandidate


class FusedCandidate(BaseModel):
    model_config = ConfigDict(frozen=True)

    faq_id: str
    question: str
    answer: str
    rrf_score: float
    semantic_rank: int | None
    semantic_distance: float | None
    bm25_rank: int | None
    bm25_score: float | None

    @property
    def sources(self) -> list[str]:
        return [name for name, rank in (("semantic", self.semantic_rank), ("keyword", self.bm25_rank)) if rank is not None]


def reciprocal_rank_fusion(
    semantic: Sequence[SemanticCandidate],
    keyword: Sequence[KeywordCandidate],
    k: int = 60,
) -> list[FusedCandidate]:
    """Fuse two ranked lists. Ranks are taken from list position (1-based), deduplicated by FAQID.

    If a FAQID repeats inside one list only its first (best) occurrence counts.
    Ordering: higher RRF score first; exact ties go to the FAQ with the better semantic rank, then the
    better keyword rank, then FAQID, so the output is fully deterministic.
    Raises InconsistentResultsError if the two lists hold different question/answer text for one FAQID.
    """
    if k < 1:
        raise ValueError("k must be at least 1.")

    sem_by_id: dict[str, tuple[int, SemanticCandidate]] = {}
    for position, cand in enumerate(semantic, start=1):
        sem_by_id.setdefault(cand.faq_id, (position, cand))
    kw_by_id: dict[str, tuple[int, KeywordCandidate]] = {}
    for position, cand in enumerate(keyword, start=1):
        kw_by_id.setdefault(cand.faq_id, (position, cand))

    fused: list[FusedCandidate] = []
    for faq_id in sem_by_id.keys() | kw_by_id.keys():
        s = sem_by_id.get(faq_id)
        w = kw_by_id.get(faq_id)
        if s and w and (s[1].question != w[1].question or s[1].answer != w[1].answer):
            raise InconsistentResultsError(f"FAQ {faq_id} has different text in the semantic and keyword results; the indexes are out of sync.")
        source = s[1] if s else w[1]  # type: ignore[index]
        score = (1.0 / (k + s[0]) if s else 0.0) + (1.0 / (k + w[0]) if w else 0.0)
        fused.append(
            FusedCandidate(
                faq_id=faq_id,
                question=source.question,
                answer=source.answer,
                rrf_score=score,
                semantic_rank=s[0] if s else None,
                semantic_distance=s[1].distance if s else None,
                bm25_rank=w[0] if w else None,
                bm25_score=w[1].bm25_score if w else None,
            )
        )
    inf = float("inf")
    fused.sort(key=lambda c: (-c.rrf_score, c.semantic_rank if c.semantic_rank is not None else inf, c.bm25_rank if c.bm25_rank is not None else inf, c.faq_id))
    return fused
