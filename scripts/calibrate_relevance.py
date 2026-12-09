#!/usr/bin/env python3
"""Measure retrieval signals for in-scope and out-of-scope queries against the LOCAL index (no Gemini calls).

Reads data/review/calibration_queries.json (git-ignored; contains FAQ-derived text) and prints numbers only:
    backend/.venv/bin/python scripts/calibrate_relevance.py
Used to choose RELEVANCE_MAX_DISTANCE. The result is a preliminary calibration, see README for its limits.
"""
import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.config import Settings  # noqa: E402
from app.retrieval import EmbeddingModel, load_hybrid_retriever  # noqa: E402

DATA = Path(__file__).resolve().parents[1] / "data" / "review" / "calibration_queries.json"


def pct(values, p):
    values = sorted(values)
    return values[min(int(len(values) * p), len(values) - 1)]


def main() -> int:
    s = Settings()
    retriever = load_hybrid_retriever(s, EmbeddingModel(s.embedding_model_name, s.embedding_model_revision))
    data = json.loads(DATA.read_text(encoding="utf-8"))
    rows_in, rows_out = [], []
    for item in data["in_scope"]:
        r = retriever.retrieve(item["query"])
        dist_of = {c.faq_id: c.semantic_distance for c in r.fused if c.semantic_distance is not None}
        fused_ids = [c.faq_id for c in r.fused]
        rows_in.append({
            "top1_dist": r.semantic[0].distance, "expected_dist": dist_of.get(item["faq_id"]),
            "expected_fused_rank": fused_ids.index(item["faq_id"]) + 1 if item["faq_id"] in fused_ids else None,
            "keyword_hits": len(r.keyword), "top1_correct": r.semantic[0].faq_id == item["faq_id"],
        })
    for item in data["out_of_scope"]:
        r = retriever.retrieve(item["query"])
        rows_out.append({"top1_dist": r.semantic[0].distance, "keyword_hits": len(r.keyword)})
    d_in = [x["top1_dist"] for x in rows_in]
    d_out = [x["top1_dist"] for x in rows_out]
    exp = [x["expected_dist"] for x in rows_in if x["expected_dist"] is not None]
    print(f"in-scope n={len(rows_in)}: top-1 distance min {min(d_in):.3f} median {statistics.median(d_in):.3f} p90 {pct(d_in,0.9):.3f} max {max(d_in):.3f}")
    print(f"  expected FAQ present in semantic top-10: {len(exp)}/{len(rows_in)}; its distance max {max(exp):.3f}")
    print(f"  top-1 correct: {sum(x['top1_correct'] for x in rows_in)}/{len(rows_in)}; expected FAQ within fused top-5: {sum(1 for x in rows_in if x['expected_fused_rank'] and x['expected_fused_rank']<=5)}/{len(rows_in)}")
    print(f"out-of-scope n={len(rows_out)}: top-1 distance min {min(d_out):.3f} median {statistics.median(d_out):.3f} max {max(d_out):.3f}; keyword hits >0 for {sum(1 for x in rows_out if x['keyword_hits'])}")
    print("\n threshold T = max top-1 distance allowed (gate passes if best semantic distance <= T)")
    print("   T     in-scope passed   expected-FAQ passed   out-of-scope rejected")
    for T in (0.45, 0.50, 0.55, 0.60, 0.65, 0.70, 0.75):
        a = sum(1 for d in d_in if d <= T)
        b = sum(1 for x in rows_in if x["expected_dist"] is not None and x["expected_dist"] <= T)
        c = sum(1 for d in d_out if d > T)
        print(f"  {T:.2f}   {a:>3}/{len(d_in)}            {b:>3}/{len(rows_in)}               {c:>3}/{len(d_out)}")
    ranked = sorted(zip(d_out, [i for i in data["out_of_scope"]]), key=lambda z: z[0])[:5]
    print("\nclosest out-of-scope queries (distance only):", [round(d, 3) for d, _ in ranked])
    worst_in = sorted(d_in, reverse=True)[:5]
    print("farthest in-scope top-1 distances:", [round(d, 3) for d in worst_in])
    return 0


if __name__ == "__main__":
    sys.exit(main())
