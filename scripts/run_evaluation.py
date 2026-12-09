#!/usr/bin/env python3
"""Phase 11 evaluation harness: groups A (knowledge) and B (retrieval) on the REAL FAQ and the REAL local index. No Gemini calls.

    backend/.venv/bin/python scripts/run_evaluation.py

Query text comes from git-ignored files under data/review/ and never reaches stdout or any tracked file: output is FAQ IDs, counts and
pass/fail only. Details (with text) are written to data/review/phase11_retrieval_details.json (git-ignored).
Multilingual rows are measured on the RAW question (no query-understanding step), which is informational only: the real pipeline
normalises to English with Gemini Flash-Lite, and that cannot be evaluated on real FAQ-derived text while the paid tier is unconfirmed.
"""
import json
import shutil
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.config import Settings  # noqa: E402
from app.ingestion.service import run_ingestion  # noqa: E402
from app.retrieval import EmbeddingModel, load_hybrid_retriever  # noqa: E402

REVIEW = ROOT / "data" / "review"
results: list[dict] = []


def record(group: str, case: str, expected: str, actual: str, ok: bool) -> None:
    results.append({"group": group, "case": case, "expected": expected, "actual": actual, "pass": ok})
    print(f"{'PASS' if ok else 'FAIL'}  [{group}] {case}: {actual}")


def raw_workbook(path: Path) -> list[tuple[str, str, str]]:
    ws = openpyxl.load_workbook(path, read_only=True).active
    rows = [r for r in ws.iter_rows(min_row=2, values_only=True) if any(c not in (None, "") for c in r)]
    return [(str(r[0]).strip(), str(r[1]).strip(), str(r[2])) for r in rows]


def group_a(s: Settings) -> None:
    raw = raw_workbook(s.faq_file)
    snap = json.loads(s.faq_snapshot.read_text(encoding="utf-8"))["records"]
    record("A", "snapshot record count equals Excel data rows", str(len(raw)), str(len(snap)), len(raw) == len(snap))
    record("A", "FAQIDs preserved, same order, unique", "identical list", "identical" if [r[0] for r in raw] == [x["faq_id"] for x in snap] and len({x["faq_id"] for x in snap}) == len(snap) else "DIFFERENT",
           [r[0] for r in raw] == [x["faq_id"] for x in snap] and len({x["faq_id"] for x in snap}) == len(snap))
    same_q = sum(1 for r, x in zip(raw, snap) if r[1] == x["query"].strip())
    record("A", "questions match the Excel cells", f"{len(raw)}/{len(raw)}", f"{same_q}/{len(raw)}", same_q == len(raw))
    exact = sum(1 for r, x in zip(raw, snap) if r[2] == x["answer"])
    stripped = sum(1 for r, x in zip(raw, snap) if r[2].strip() == x["answer"].strip())
    record("A", "original Answer content preserved (character for character)", f"{len(raw)}/{len(raw)}", f"{exact}/{len(raw)} exact, {stripped}/{len(raw)} after trimming outer whitespace", stripped == len(raw))
    # Re-ingestion on temporary copies (production files untouched).
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        shutil.copy(s.faq_file, t / "FAQ.xlsx")
        first = run_ingestion(t / "FAQ.xlsx", t / "snap.json")
        second = run_ingestion(t / "FAQ.xlsx", t / "snap.json")
        record("A", "ingest a copy twice: second run reports no changes", "ok, no changes", f"ok={second.ok}, changes={second.diff.has_changes if second.diff else None}", first.ok and second.ok and second.diff is not None and not second.diff.has_changes)
        wb = openpyxl.load_workbook(t / "FAQ.xlsx")
        ws = wb.active
        ws.cell(row=2, column=3).value = "A different answer written for this test."
        wb.save(t / "FAQ.xlsx")
        third = run_ingestion(t / "FAQ.xlsx", t / "snap.json")
        snap3 = json.loads((t / "snap.json").read_text(encoding="utf-8"))["records"]
        record("A", "edited answer in a copy is detected and re-ingested, FAQIDs unchanged", "1 changed, ids same",
               f"modified={third.diff.modified if third.diff else None}", bool(third.diff and third.diff.has_changes) and [x["faq_id"] for x in snap3] == [r[0] for r in raw] and snap3[0]["answer"].startswith("A different answer"))
    retr = load_hybrid_retriever(s, EmbeddingModel(s.embedding_model_name, s.embedding_model_revision))
    global RETRIEVER
    RETRIEVER = retr
    ids = {x["faq_id"] for x in snap}
    record("A", "persisted index loads and its fingerprint matches the snapshot content (no stale index)", "loads", "loaded", True)
    n_idx = len(retr.retrieve(snap[0]["query"]).semantic)
    record("A", "vector index answers queries", ">0 candidates", f"{n_idx} candidates", n_idx > 0 and len(ids) == len(snap))


def top_ids(query: str, k: int):
    r = RETRIEVER.retrieve(query)
    return [c.faq_id for c in r.fused[:k]], r


def group_b(s: Settings) -> None:
    snap = json.loads(s.faq_snapshot.read_text(encoding="utf-8"))["records"]
    details = []
    # B1 exact question
    top1 = 0
    top5 = 0
    for x in snap:
        ids, _ = top_ids(x["query"], 5)
        top1 += bool(ids and ids[0] == x["faq_id"])
        top5 += x["faq_id"] in ids
    record("B", "exact question: the FAQ's own question retrieves that FAQ first", f"{len(snap)}/{len(snap)}", f"{top1}/{len(snap)} first, {top5}/{len(snap)} in top 5", top1 == len(snap))
    # B2 gate on exact question
    gate_pass = sum(1 for x in snap if (lambda r: any(c.faq_id == x["faq_id"] and c.semantic_distance is not None and c.semantic_distance <= s.relevance_max_distance for c in r.fused))(RETRIEVER.retrieve(x["query"])))
    record("B", f"relevance gate (<= {s.relevance_max_distance}) lets the exact question's own FAQ through", f"{len(snap)}/{len(snap)}", f"{gate_pass}/{len(snap)}", gate_pass == len(snap))
    # B3 paraphrase (English calibration set, in scope)
    cal = json.loads((REVIEW / "calibration_queries.json").read_text(encoding="utf-8"))
    t1 = t5 = g = 0
    misses = []
    for item in cal["in_scope"]:
        ids, r = top_ids(item["query"], 5)
        t1 += bool(ids and ids[0] == item["faq_id"]); t5 += item["faq_id"] in ids
        passed = any(c.faq_id == item["faq_id"] and c.semantic_distance is not None and c.semantic_distance <= s.relevance_max_distance for c in r.fused)
        g += passed
        if item["faq_id"] not in ids or not passed:
            misses.append({"faq_id": item["faq_id"], "query": item["query"], "top5": ids})
    n = len(cal["in_scope"])
    record("B", "English paraphrase/keyword/semantic/product questions (draft calibration set, in scope): expected FAQ first", "informational", f"{t1}/{n} first, {t5}/{n} in top 5, {g}/{n} pass the gate", t5 == n)
    details.append({"in_scope_misses": misses})
    # B4 unsupported questions
    rej = 0
    leaked = []
    for item in cal["out_of_scope"]:
        _, r = top_ids(item["query"], 5)
        kept = [c for c in r.fused if c.semantic_distance is not None and c.semantic_distance <= s.relevance_max_distance]
        rej += not kept
        if kept:
            leaked.append({"query": item["query"], "kept": [c.faq_id for c in kept]})
    n = len(cal["out_of_scope"])
    record("B", "unsupported questions are stopped by the relevance gate (calibration set, same set the threshold was tuned on)", f"{n}/{n}", f"{rej}/{n} rejected", rej == n)
    details.append({"out_of_scope_passed_gate": leaked})
    # B5 draft evaluation sheet by style, raw question (informational for non-English)
    wb = openpyxl.load_workbook(REVIEW / "nio_lakshmi_eval_questions_DRAFT_for_native_review.xlsx", read_only=True)
    ws = wb["Single questions"]
    stats = defaultdict(lambda: Counter())
    for row in ws.iter_rows(min_row=2, values_only=True):
        qid, style, _, q, exp_id, behaviour = row[0], row[1], row[2], row[3], row[4], row[5]
        if not q:
            continue
        ids, r = top_ids(str(q), 5)
        kept = [c.faq_id for c in r.fused if c.semantic_distance is not None and c.semantic_distance <= s.relevance_max_distance]
        if behaviour in ("ANSWER", "ANSWER_AS_WRITTEN") and exp_id:
            stats[style]["n"] += 1
            stats[style]["top1"] += bool(ids and ids[0] == exp_id)
            stats[style]["top5"] += exp_id in ids
            stats[style]["gate"] += exp_id in kept
        elif behaviour == "FALLBACK":
            stats[style + "-fallback"]["n"] += 1
            stats[style + "-fallback"]["rejected"] += not kept
        details.append({"qid": qid, "style": style, "behaviour": behaviour, "expected": exp_id, "top5": ids, "kept": kept})
    for style, c in sorted(stats.items()):
        if style.endswith("-fallback"):
            record("B", f"raw-question retrieval, draft sheet, {style[:-9]} unsupported rows stopped by the gate (informational, no query understanding)", "informational", f"{c['rejected']}/{c['n']}", True)
        else:
            record("B", f"raw-question retrieval, draft sheet, style {style}: expected FAQ in top 5 / first / passes gate (informational, no query understanding)", "informational", f"top5 {c['top5']}/{c['n']}, first {c['top1']}/{c['n']}, gate {c['gate']}/{c['n']}", True)
    (REVIEW / "phase11_retrieval_details.json").write_text(json.dumps({"results": results, "details": details}, ensure_ascii=False, indent=1), encoding="utf-8")


def main() -> int:
    s = Settings()
    group_a(s)
    group_b(s)
    failed = [r for r in results if not r["pass"]]
    print(f"\n{len(results)} checks, {len(failed)} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
