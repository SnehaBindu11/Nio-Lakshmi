"""Live answer-generation evaluation (real gemini-3.8-flash, invented FAQ text only).

    cd backend && source .venv/bin/activate
    python -m tests.live.run_eval_answers dev|heldout [case ids...]
"""
import asyncio
import collections
import json
import statistics
import sys
import time
from pathlib import Path

from app.answering import AnswerService, EvidenceFAQ
from app.answering.prompts import PROMPT_VERSION
from app.config import Settings
from app.llm import GeminiInteractionsClient, LLMError, LLMProviderError
from tests.live.answer_cases import DEV, HELDOUT, KB, check
from tests.live.guard import GuardedClient

OUT_DIR = Path(__file__).resolve().parents[3] / "data" / "review"
latency: dict[str, float] = {}


async def run_case(service, case, sem):
    async with sem:
        for attempt in range(3):
            t0 = time.monotonic()
            try:
                result = await service.answer(case.question, case.language, [KB[i] for i in case.ev], case.history)
                latency[case.id] = time.monotonic() - t0
                return case, result, None
            except LLMProviderError as exc:
                if exc.kind == "rate_limit" and attempt < 2:
                    await asyncio.sleep(20)
                    continue
                return case, None, f"provider_error:{exc.kind}"
            except LLMError as exc:
                return case, None, f"{type(exc).__name__}: {getattr(exc, 'reason', str(exc))}"


async def main(which: str, only: set[str] | None = None) -> int:
    cases = [c for c in {"dev": DEV, "heldout": HELDOUT}[which] if not only or c.id in only]
    s = Settings()
    if s.gemini_api_key is None or not s.gemini_answer_model:
        print("GEMINI_API_KEY / GEMINI_ANSWER_MODEL missing"); return 2
    inner = GeminiInteractionsClient(s.gemini_api_key.get_secret_value(), timeout_seconds=s.gemini_timeout_seconds,
                                     max_attempts=s.gemini_max_attempts, deadline_seconds=s.gemini_deadline_seconds)
    # faq_content_allowed=True is safe HERE only because every request passes the guard and the KB is invented.
    service = AnswerService(GuardedClient(inner), model=s.gemini_answer_model, thinking_level=s.gemini_answer_thinking_level,
                            faq_content_allowed=True, max_evidence=s.answer_max_evidence, max_turns=s.max_conversation_turns)
    sem = asyncio.Semaphore(2)
    started = time.time()
    outcomes = await asyncio.gather(*(run_case(service, c, sem) for c in cases))
    rows, by_style, tin, tout, tthink = [], collections.defaultdict(lambda: [0, 0]), 0, 0, 0
    for case, result, error in outcomes:
        problems = [error] if error else check(case, result)
        ok = not problems
        by_style[case.style][1] += 1; by_style[case.style][0] += ok
        if result and result.usage:
            tin += result.usage.input_tokens; tout += result.usage.output_tokens; tthink += result.usage.thought_tokens
        rows.append({"id": case.id, "style": case.style, "question": case.question, "ok": ok, "problems": problems,
                     "result": result.model_dump(exclude={"usage"}) if result else None})
        print(f"{'PASS' if ok else 'FAIL'} {case.id} [{case.style}] {case.question[:50]!r}")
        if result:
            print(f"       -> {result.status} {result.faq_ids} | {result.answer[:150]!r}")
        for p in problems:
            print(f"       !! {p}")
    total_ok = sum(r["ok"] for r in rows)
    print(f"\n=== {which} set (prompt {PROMPT_VERSION}, model {s.gemini_answer_model}, thinking {s.gemini_answer_thinking_level}): {total_ok}/{len(rows)} passed in {time.time()-started:.0f}s ===")
    for style, (ok, n) in by_style.items():
        print(f"  {style:22s} {ok}/{n}")
    if latency:
        lat = sorted(latency.values())
        print(f"  latency of successful calls: median {statistics.median(lat):.1f}s, p90 {lat[max(int(len(lat)*0.9)-1,0)]:.1f}s, max {lat[-1]:.1f}s (n={len(lat)})")
    calls = max(sum(1 for r in rows if r['result'] and r['result']['llm_called']), 1)
    print(f"  tokens: input {tin}, output {tout}, thinking {tthink}; avg per call: in {tin//calls}, out {tout//calls}, thinking {tthink//calls}")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / f"live_answers_{which}_{PROMPT_VERSION}_{int(time.time())}.json"
    out.write_text(json.dumps({"set": which, "prompt": PROMPT_VERSION, "model": s.gemini_answer_model, "passed": total_ok, "total": len(rows), "rows": rows}, ensure_ascii=False, indent=1))
    print("  details:", out)
    return 0 if total_ok == len(rows) else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "dev", set(sys.argv[2:]) or None)))
