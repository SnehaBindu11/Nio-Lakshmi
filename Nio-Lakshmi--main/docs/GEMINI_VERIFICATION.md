# Gemini API verification record (Phase 5 pre-implementation checks)

Verified: **2026-12-08**. Status: **models and API APPROVED by the owner 2026-12-08**: `gemini-3.5-flash-lite` (query understanding), `gemini-3.8-flash` (answers, Phase 6), Interactions API behind one wrapper module (`backend/app/llm/gemini_client.py`).

## Sources read (official, fetched 2026-12-08)
`ai.google.dev` now redirects to `aistudio.google.com/docs`. Pages read: `/docs/models`, `/docs/deprecations`, `/docs/pricing`, `/docs/models/gemini-3.5-flash-lite`, `/docs/models/gemini-3.8-flash`, `/docs/whats-new-gemini-3.6` (Flash-Lite 3.5 migration), `/docs/whats-new-gemini-3.8`, `/docs/get-started.md`, `/docs/structured-output.md`, `/docs/thinking.md`, `/llms.txt`. Re-verify before any change: these pages change often.

## Candidate models (from the docs and from `models.list` with the project key)
| Model id | Status (docs) | Shutdown | Verdict |
|---|---|---|---|
| `gemini-3.5-flash-lite` | Stable, released 2026-07-21 | none announced | **Recommended Flash-Lite role** |
| `gemini-3.8-flash` | Stable, released 2026-09-02 | none announced | **Recommended Flash role** |
| `gemini-3.6-flash` | Stable, 2026-07-21 | none announced | Alternative Flash (same price) |
| `gemini-3.1-flash-lite` | Stable | earliest **2027-05-07**, replacement 3.5-flash-lite | Rejected (shutdown) |
| `gemini-2.5-flash-lite` | not deprecated | none | Rejected (access requires prior 2.5 usage; older) |
| `gemini-2.5-flash`, `gemini-3.5-flash`, `gemini-3.7-flash` | deprecated / withdrawn | n/a | **Rejected: the endpoint silently re-routes to a different model** (violates the no-silent-model-switch rule) |
| `gemini-4-hydrogen` / `-neon` / `-carbon` | released Nov 2026, no shutdown announced | none | Not "Flash"/"Flash-Lite" roles named in the spec; hydrogen/neon cost $1.50 / $7.50 per 1M tokens. Owner decision if ever wanted. |

## Pricing (paid tier, per 1M tokens, standard)
| Model | Input | Output (includes thinking tokens) |
|---|---|---|
| gemini-3.5-flash-lite | $0.30 | $2.50 |
| gemini-3.8-flash | $0.75 through 2026-12-31, **$1.50 from 2027-01-01** | $3.75 through 2026-12-31, **$7.50 from 2027-01-01** |
Free tier: free of charge, but the docs state **free-tier content is used to improve Google's products ("Used to improve our products: Yes"); paid tier: No.** Which tier the project key is on is unknown (to be confirmed by the owner) and matters because real FAQ-related text is sent to the API.
Rough cost estimate (assumptions, to be measured in Phases 5-6): about 2,000 input + 150 output tokens per Flash-Lite call and 2,500 input + 500 output per Flash call gives roughly $0.001 + $0.0075 per chat message at 2027 prices (about $8-9 per 1,000 messages).

## API behaviour that the implementation must respect (from the docs)
- `temperature`, `top_p`, `top_k` are deprecated for these models (ignored now, HTTP 400 in future generations) and `candidate_count` is unsupported: **never send them**. Determinism comes from explicit system instructions and structured output.
- Prefilled model turns (request ending with a `model` turn) return HTTP 400.
- `thinking_budget` is replaced by `thinking_level`. gemini-3.5-flash-lite: default `minimal` (also low/medium/high). gemini-3.8-flash: default `medium`, **`minimal` is not supported**. Thinking tokens are billed as output.
- The docs call `generateContent` a **legacy** API and say to use the **Interactions API** (`client.interactions`) by default. The Interactions endpoint is served under `/v1beta/`.
- `store=False` makes the call stateless: conversation memory stays in our backend (matches the session-memory design). The default is server-side stored interactions.

## SDK: google-genai 3.8.0 (owner-approved, pinned)
Direct dependencies: anyio, google-auth[requests], httpx2, pydantic, requests, tenacity, websockets, typing-extensions, distro, sniffio (adds cryptography, cffi, pyasn1 transitively). `httpx2` also removes Starlette's test-client `httpx2` warning. Verified from the installed package:
- `genai.Client(api_key=...)`; `client.interactions.create(*, model, input, system_instruction, generation_config, response_format, store, timeout, previous_interaction_id, tools, ...)`; async twin `client.aio.interactions`.
- Result: `interaction.output_text`, `.status`, `.model`, `.usage` (`total_input_tokens`, `total_output_tokens`, `total_thought_tokens`).
- Structured output: `response_format={"type": "text", "mime_type": "application/json", "schema": Model.model_json_schema()}`; thinking: `generation_config={"thinking_level": "minimal"}`.
- Errors: `google.genai.errors.APIError` (`code`, `status`, `message`) with subclasses `ClientError` and `ServerError`.
- Legacy path also available: `client.models.generate_content(model=, contents=, config=GenerateContentConfig(...))`.

## One live call (2026-12-08)
Model `gemini-3.5-flash-lite`, Interactions API, `store=False`, `thinking_level=minimal`, JSON schema response, with the neutral example question from the specification. Result: status `completed`; the model reported by the API equals the model requested (no re-routing); 48 input / 55 output / 0 thinking tokens; the output validated against the Pydantic schema; the original query was returned verbatim; language detected as "Hinglish"; the normalized query was "What products do you have available?". A single call is not evidence of reliability: quality is measured in Phase 5 testing. An earlier `models.list` call confirmed the key is valid and lists 28 models.
Not yet verified: `gemini-3.8-flash` generation (Phase 6, after approval).


## Findings from Phase 5 implementation and live testing (2026-12-08)
**SDK behaviour verified by experiment (local test server, no API calls):**
- The Interactions API raises its own error classes (module `google.genai._gaos.lib.compat_errors`: `APITimeoutError`, `APIStatusError` and subclasses `NotFoundError`/`BadRequestError`/`RateLimitError`/`InternalServerError`, `APIConnectionError`). They are NOT `google.genai.errors.APIError`. Only the wrapper imports them; the SDK version is pinned for that reason.
- **Default retries are on**: an unconfigured call made **5 HTTP requests over 7.2 s** against a failing server (retries on 408/409/429/5xx). The wrapper sets the policy explicitly (`GEMINI_MAX_ATTEMPTS`, default 2 = one retry, same model only; verified: attempts=1 -> 1 request, attempts=2 -> 2 requests on 503/429, 400 never retried).
- **`timeout` does not bound the total wait.** It limits HTTP phases per attempt. A live run measured a single call lasting 53.5 s with a 15 s timeout. The wrapper therefore adds a hard overall deadline (`GEMINI_DEADLINE_SECONDS`, default 20 s) around the whole call; tested, and removing it fails a test.
- An invalid API key is reported by Gemini as **HTTP 400** ("API key not valid"), an unknown model as **404**. Classified as `auth` and `not_found`.

**Silent re-routing:** the deprecations page says `gemini-2.5-flash`, `gemini-3.5-flash` and `gemini-3.7-flash` are served by other models. A probe of `gemini-3.7-flash` returned a 400 that mentioned a thinking-level restriction belonging to the replacement model (consistent with re-routing), then a 503. It was NOT determined whether the response `model` field reveals the substitute, so the wrapper's served-model check is an unverified extra guard. The reliable protection is that settings reject those ids outright.

**Live evaluation of query understanding** (`gemini-3.5-flash-lite`, Interactions API, `store=False`, `thinking_level=minimal`, prompt `qu-v1`; synthetic invented-store text only; run with `python -m tests.live.run_eval dev|heldout`):
| Set | Cases | First run | Notes |
|---|---|---|---|
| DEV | 36 | 34 passed | The 2 misses were provider problems (one HTTP 503, one timeout), not understanding errors; both passed on re-run. The prompt was never changed after seeing results. |
| HELD-OUT (different products, run once) | 20 | 19 passed | The single miss was a bug in MY check (it looked for "4199" but the model correctly kept "₹4,199"); the check was corrected after the run and the stored output passes. |
Coverage: English, Telugu script, Tenglish, Hindi script, Hinglish, code-mixed/misspelled, ordinal and pronoun follow-ups, explicit language requests, unresolvable references (clarification), prompt-injection attempts. These are 56 cases written by the AI assistant, not an independent evaluation set; the non-English wording is not yet native-reviewed; no accuracy percentage is claimed.
Measured per call: about 2,200 input tokens (the system prompt with 13 examples is most of it), about 75 output tokens, 0 thinking tokens, i.e. roughly **$0.0009 per message at paid-tier prices** (to be re-checked).
Latency of successful calls: median 1.0-1.4 s, but p90 9.2 s in the held-out run and one 53.5 s outlier before the deadline existed. Provider problems seen: 2 of 36 calls in the dev run (503 and timeout), 0 of 20 in the held-out run, plus a 503 on the retired model during probing.

**Data-protection caveat (unresolved):** the key's billing tier is unconfirmed. Until the owner confirms a paid tier, only invented text may be sent. `tests/live/guard.py` blocks any request containing real FAQ text or the company name before it leaves the machine (tested offline, including against the real local snapshot).


## Phase 6 findings: answer generation with gemini-3.8-flash (2026-12-08)
**The live evaluation of gemini-3.8-flash could NOT be completed.** A first run of the 24-case dev set produced 23 timeouts at the 20 s deadline and 1 pass (the no-evidence case, which makes no model call). That is an infrastructure result and says nothing about answer quality. Diagnosis with tiny generic calls:
- `gemini-3.8-flash` call #1: no reply within 60 s; call #2: **HTTP 429**; call #3: HTTP 503. `gemini-3.5-flash-lite` answered normally at the same time (5.3 s).
- The provider's message for the 429: *"Rate limit exceeded for model gemini-3.8-flash (limit: **20 requests per day on Free Tier**). Please retry in 22h40m."* The dev run (and its retries) used the whole free daily allowance. Per the official rate-limit page, daily quotas reset at **midnight Pacific time**, are applied **per project**, and rise automatically with a paid billing tier. Exact per-model limits are shown only in the AI Studio dashboard.
- Why the first calls timed out instead of returning results is unknown (provider load on 3.8 Flash was also visible as a 503 "high demand" on the neighbouring 3.7 Flash earlier in the day). Observed latency of `gemini-3.5-flash-lite` was also worse than earlier (5.3-6.5 s versus 1.0-1.4 s).
- **Consequence:** on the free tier the chatbot could serve at most about 20 answer generations per day, so a paid tier is needed for any real use, not only for the data-protection reason.
- The wrapper now classifies this case as `quota` (not retryable, logged at ERROR); users get the generic "having trouble answering" message instead of a misleading "try again in a moment".

**What was verified despite the blocker:** one request-shape probe through `gemini-3.5-flash-lite` (NOT the answer model; used only because 3.8 Flash's quota was gone) with the exact request the answer service builds (dynamic enum of allowed FAQ ids in the JSON schema, `thinking_level=low`, invented evidence). The API accepted it and the reply parsed and passed every grounding check (status `answered`, cited `K01`, number and language rules). Tokens: 2,152 input, 43 output. This is **not** evidence about 3.8 Flash's answer quality.
Rough cost estimate for the answer step (unmeasured for 3.8 Flash): about 2,150 input tokens plus roughly 100-300 output/thinking tokens, which is about $0.004-0.006 per answer at the 2027 prices ($1.50 / $7.50 per 1M tokens), about half that in December 2026. With the understanding step the total is about $0.005-0.007 per chat message.
**Still to do when quota or a paid tier is available:** run `python -m tests.live.run_eval_answers dev` and then `heldout` once (36 invented cases; prompt `ans-v1` has not been tuned or changed), and report the results here.


## Phase 7 live check: sessions with the real model (2026-12-08)
Three minimal `gemini-3.5-flash-lite` calls with invented text (no 3.8 Flash call): (1) with the product list in the session history the model resolved "What is the price of the second one?" to the K350; (2) after 10 neutral turns pushed the list out of the 10-turn window it asked for clarification; (3) after a session reset it asked for clarification. The first run of (2) FAILED because my filler messages ("Is store 0 open?", "Is store 1 open?") were themselves an enumeration: the model resolved "second one" to "store 1" (normalized query "What is the price of store 1?", no clarification). That is a test-design flaw, but it also shows a real limitation: the model may bind an ordinal to any enumerable item in recent turns instead of asking, despite the prompt rule. The test was changed to neutral fillers and then passed. Not changed: prompt `qu-v1` (a tightening such as "ordinals refer only to items listed in the assistant's most recent reply, otherwise ask" is recommended and needs re-validation). Provider reliability today: one HTTP 503 "high demand" on Flash-Lite during diagnosis; the retry succeeded.


## Ordinal rule re-validation: prompt qu-v2 (2026-12-09)
Owner approved tightening the rule to "the assistant's most recent reply only", with at most 10 minimal live calls. Used 9 (`python -m tests.live.run_eval ordinal`, Flash-Lite, one attempt each, sequential). Result **8/9**: the original failure (numbered "store" filler) now asks for clarification; list-in-last-reply (English, Tenglish, Hindi), "the last one", attribute reference ("9 kg wale ki price?"), pronoun and ambiguous-pronoun regression cases all pass (median 0.8 s, ~2,700 input tokens per call with the longer prompt). The one failure: with the product list in the previous turn and the latest reply "You're welcome!", the model still resolved "the second one" to the K350. The rule is therefore also enforced in code (references.py, see README); validated offline against all 68 stored real model outputs (triggers only on that case), with 18 new tests. The code guard itself was not exercised live (no calls left in the budget). The 65-case live suite was not re-run on qu-v2.


## Phase 8 live findings (2026-12-09)
- **Real server run** (Uvicorn, real FAQ index, real key, `GEMINI_PAID_TIER_CONFIRMED=false`): 2 Flash-Lite calls, neither with FAQ content: an unrelated question gave `fallback` via the relevance gate (understanding 1.1 s, retrieval 35 ms, no answer-model call) and an unresolvable reference gave `clarification`. The server log held no message text, key or session id. The first start FAILED because of a bug in my own factory code (`retriever.fingerprint` did not exist); no test had built the real pipeline. Fixed, and `build_pipeline` now has 6 tests.
- **gemini-3.8-flash availability today:** through the real HTTP app the answer step returned HTTP 503 twice and a client timeout once (10 s), while Flash-Lite answered in about 1.2 s. The provider failures were reported to the user as the designed friendly errors (`ai_timeout` 504, `ai_unavailable` 503). A full answer with the approved answer model could therefore NOT be verified.
- **Timeout configuration flaw found and fixed:** the per-attempt timeout (10 s) was shorter than the 20 s deadline and timeouts are not retried, so slow-but-working calls were cut off at 10 s. `GEMINI_TIMEOUT_SECONDS` now defaults to 20 so the deadline is the single effective limit.
- **End-to-end plumbing check** (`LIVE_API_ANSWER_MODEL=gemini-3.5-flash-lite`, because 3.8 Flash was unavailable; invented KB only; 5 calls, behind the guard): question answered from the KB, a follow-up ("the second one") resolved through real session memory and answered with the FAQ price, and an unrelated question hit the gate and returned the fallback. This verifies the pipeline with real Gemini calls but is NO evidence about 3.8 Flash's answer quality.
- **Relevance gate calibration** (no Gemini calls): see README, "Chat API". Preliminary, thin margin, English queries written by the AI assistant.
