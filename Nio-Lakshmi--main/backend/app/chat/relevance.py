"""Relevance gate (spec step 8). A top rank alone does not prove a FAQ is relevant.

Rule: only candidates whose own SEMANTIC distance is <= RELEVANCE_MAX_DISTANCE are passed on as evidence (in RRF order, at most
`max_evidence`); if none qualifies, the fallback is used. RRF scores are never used as confidence.
The threshold is PRELIMINARY (see README): calibrated on 52 in-scope and 32 out-of-scope English queries against the real
index, with a thin margin (0.625 vs 0.663). The answer step's own `not_found` verdict and grounding checks are a second line.
"""
from app.answering.models import EvidenceFAQ
from app.retrieval import HybridResult


class RelevanceGate:
    def __init__(self, max_distance: float) -> None:
        if max_distance <= 0:
            raise ValueError("max_distance must be positive.")
        self.max_distance = max_distance

    def select(self, result: HybridResult, max_evidence: int) -> list[EvidenceFAQ]:
        """Evidence for the answer step; an empty list means 'no sufficiently relevant FAQ' (use the fallback).

        Only candidates whose own semantic distance is within the threshold qualify (keyword-only candidates have no
        distance and never qualify), so a query whose best match is too far away yields nothing, and weak candidates
        are never mixed in next to a good one.
        """
        kept = [c for c in result.fused if c.semantic_distance is not None and c.semantic_distance <= self.max_distance]
        return [EvidenceFAQ.from_candidate(c) for c in kept[:max_evidence]]
