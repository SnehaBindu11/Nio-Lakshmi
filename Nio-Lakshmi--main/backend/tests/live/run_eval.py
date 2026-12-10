"""Run the live query-understanding evaluation against the real Gemini API (synthetic cases only).

    cd backend && source .venv/bin/activate
    python -m tests.live.run_eval dev        # the set used to tune the prompt
    python -m tests.live.run_eval heldout    # run once after tuning
"""
import asyncio
import collections
import json
import statistics
import sys
import time
from pathlib import Path

from app.config import Settings
from app.llm import GeminiInteractionsClient, LLMError, LLMProviderError
from app.understanding import QueryUnderstandingService
from app.understanding.prompts import PROMPT_VERSION
from tests.live.cases import DEV, HELDOUT, ORDINAL, check
from tests.live.guard import GuardedClient

case_latency: dict[str, float] = {}
OUT_DIR = Path(__file__).resolve().parents[3] / "data" / "review"


async def run_case(service, case, sem):
    async with sem:
        for attempt in range(3):
            t0 = time.monotonic()
            try:
                result = await service.understand(case.message, case.history)
                case_latency[case.id] = time.monotonic() - t0
                return case, result, None
            except LLMProviderError as exc:
                if exc.kind == "rate_limit" and attempt < 2:
                    await asyncio.sleep(20)
                    continue
                return case, None, f"provider_error:{exc.kind}"
            except LLMError as exc:
                return case, None, f"{type(exc).__name__}: {getattr(exc, 'reason', str(exc))}"


async def main(which: str, only: set[str] | None = None) -> int:
    cases = [c for c in {"dev": DEV, "heldout": HELDOUT, "ordinal": ORDINAL}[which] if not only or c.id in only]
    s = Settings()
    if s.gemini_api_key is None:
        print("GEMINI_API_KEY missing"); return 2
    inner = GeminiInteractionsClient(s.gemini_api_key.get_secret_value(), timeout_seconds=s.gemini_timeout_seconds, max_attempts=1 if which == "ordinal" else s.gemini_max_attempts, deadline_seconds=s.gemini_deadline_seconds)
    service = QueryUnderstandingService(GuardedClient(inner), model=s.gemini_normalizer_model, thinking_level=s.gemini_normalizer_thinking_level,
                                        max_turns=s.max_conversation_turns, max_message_length=s.max_message_length)
    sem = asyncio.Semaphore(1 if which == "ordinal" else 2)
    started = time.time()
    outcomes = await asyncio.gather(*(run_case(service, c, sem) for c in cases))
    rows, by_style, tin, tout, tthink = [], collections.defaultdict(lambda: [0, 0]), 0, 0, 0
    for case, result, error in outcomes:
        problems = [error] if error else check(case, result)
        ok = not problems
        by_style[case.style][1] += 1
        by_style[case.style][0] += ok
        if result:
            tin += result.usage.input_tokens; tout += result.usage.output_tokens; tthink += result.usage.thought_tokens
        rows.append({"id": case.id, "style": case.style, "message": case.message, "ok": ok, "problems": problems,
                     "result": result.model_dump(exclude={"usage"}) if result else None})
        print(f"{'PASS' if ok else 'FAIL'} {case.id} [{case.style}] {case.message[:52]!r}")
        if result:
            print(f"       -> {result.detected_language}/{result.response_language} | {result.normalized_query[:90]!r} | clarify={result.needs_clarification} | {result.corrections or ''}")
        for p in problems:
            print(f"       !! {p}")
    total_ok = sum(r["ok"] for r in rows)
    print(f"\n=== {which} set (prompt {PROMPT_VERSION}, model {s.gemini_normalizer_model}): {total_ok}/{len(rows)} passed in {time.time()-started:.0f}s ===")
    for style, (ok, n) in by_style.items():
        print(f"  {style:18s} {ok}/{n}")
    if case_latency:
        lat = sorted(case_latency.values())
        print(f"  latency of successful calls: median {statistics.median(lat):.1f}s, p90 {lat[int(len(lat)*0.9)-1]:.1f}s, max {lat[-1]:.1f}s (n={len(lat)})")
    print(f"  tokens: input {tin}, output {tout}, thinking {tthink}; avg input/call {tin//max(len(rows),1)}")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / f"live_{which}_{PROMPT_VERSION}_{int(time.time())}.json"
    out.write_text(json.dumps({"set": which, "prompt": PROMPT_VERSION, "model": s.gemini_normalizer_model, "passed": total_ok, "total": len(rows), "rows": rows}, ensure_ascii=False, indent=1))
    print("  details:", out)
    return 0 if total_ok == len(rows) else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "dev", set(sys.argv[2:]) or None)))
