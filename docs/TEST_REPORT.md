# Nio Lakshmi MVP 1.0: Phase 11 test report (prototype and demo, free tier)

Scope decision (owner, 2026-12-09): this is a **prototype and demo on the Gemini free tier**. `GEMINI_PAID_TIER_CONFIRMED` stays `false`, so no real FAQ text is sent to Gemini and real-FAQ answers are blocked by design (friendly 503). AWS deployment, production domains and proxy-header handling are **out of scope**, not failed.

Run date: 2026-12-09 (sandbox container, Chromium via Playwright, Docker 29.9.3). No FAQ text appears in this file: FAQ items are referred to by FAQID only.
No success percentage is claimed. Counts are the raw results of the runs listed in section 1. Where the real answer model (`gemini-3.8-flash`) would be needed, the status is **NOT VERIFIED**.

## 0. Read this first

| What | Status |
|---|---|
| Real answer model `gemini-3.8-flash` | **NOT VERIFIED.** It timed out (20 s deadline) in the last attempt; 1 of the 2 allowed retry calls was used. The last call waits for the daily quota reset, then for the paid tier. No other model is substituted. |
| Real FAQ content sent to Gemini | Never (paid tier not confirmed, `GEMINI_PAID_TIER_CONFIRMED=false`). So no multilingual, memory or grounding test has run against the real FAQ with a real model. |
| Multilingual understanding with the real normaliser on real FAQ questions | **NOT VERIFIED** (would send real FAQ-derived text to Gemini). Earlier live runs used invented text only (see `docs/GEMINI_VERIFICATION.md`). |
| Native-speaker review of Telugu/Hindi/Tenglish/Hinglish texts | **Pending.** The evaluation sheet is a DRAFT. |
| Deployed service on AWS | **OUT OF SCOPE** (prototype and demo; owner decision). Only a local container run was verified. |

## 1. Runs and raw totals

| Run | Command | Result |
|---|---|---|
| Backend offline tests (invented KB, scripted models, real MiniLM + ChromaDB + BM25) | `cd backend && .venv/bin/python -m pytest` | 656 passed, 0 failed, 60 live tests deselected |
| Frontend unit tests | `cd frontend && npx vitest run` | 158 passed, 0 failed |
| Frontend type check and builds | `npx tsc -b`, `npm run build`, `npm run build:widget` | clean |
| Real-browser UI checks (4 screen sizes, error states, storage, real-backend greeting/fallback) | `node e2e/run.mjs` | 75 checks passed, 0 failed |
| Real-browser widget host-page checks (clean and aggressive host) | `node e2e/widget.mjs` | 41 checks passed, 0 failed (plus 1 more with `REAL_BACKEND=1`, passed) |
| FAQ knowledge + retrieval evaluation on the REAL FAQ and index, no Gemini | `backend/.venv/bin/python scripts/run_evaluation.py` | 20 checks: 19 passed, **1 failed** (see B3) |
| Container: build, ingest real FAQ, start, `/health`, greeting | `docker build/run` (README, Docker section) | passed |
| Live HTTP security probes against a running backend | curl (section G) | passed as expected |

## A. FAQ knowledge

| Test case | Expected | Actual | Status | Issue / action |
|---|---|---|---|---|
| Snapshot record count equals Excel data rows | 80 = 80 | 80 | PASS | |
| FAQIDs preserved, same order, unique | identical | identical | PASS | |
| Questions match the Excel cells | 80/80 | 80/80 | PASS | |
| Original Answer content preserved | 80/80 | 80/80 character for character | PASS | |
| Ingest a copy twice | second run: no changes | no changes | PASS | |
| Edited answer (in a temporary copy) | detected, FAQIDs unchanged | 1 modified, ids unchanged | PASS | production data untouched |
| Persisted index loads, not stale | loads | loaded; 10 candidates per query | PASS | |
| Invalid/duplicate/blank-row handling, re-index rebuild, stale-index refusal | see tests | 25 + 17 + 11 + 30 + 22 offline tests pass | PASS | invented data only |

## B. Retrieval (real FAQ, real index, raw question, no Gemini)

| Test case | Expected | Actual | Status | Issue / action |
|---|---|---|---|---|
| B1 Exact question (each of 80 FAQs' own question) | own FAQ ranked first | 80/80 first | PASS | |
| B2 Exact question passes the relevance gate (<= 0.65) | 80/80 | 80/80 | PASS | |
| B3 English paraphrase / keyword / semantic / product questions (52, draft set) | expected FAQ in fused top 5 for all | 51/52 in top 5; 48/52 ranked first; 52/52 pass the gate | **FAIL (1)** | The query for FAQ053 is not in the top 5 (the top candidates are FAQ067, FAQ075, FAQ005, FAQ012, FAQ064). Corrective action: not changed; needs native-reviewed paraphrases and an evaluation with query understanding on, which needs the paid tier. Do not tune on this one case. |
| B4 Unsupported questions (32, same set the 0.65 threshold was tuned on) | all stopped by the gate | 32/32 | PASS | Not independent: the threshold was tuned on this set. |
| B5 Draft sheet, English style (12) | informational | in top 5 12/12, first 12/12, gate 12/12 | INFO | |
| B5 Hinglish (13) / Tenglish (13), raw | informational | top 5 13/13 and 13/13; first 13/13 and 11/13; gate 10/13 and 11/13 | INFO | Latin-script text works partly on the raw question. |
| B5 Telugu script (13) / Hindi script (13), raw | informational | top 5 5/13 and 5/13; gate 5/13 and 2/13 | INFO | MiniLM is weak on Indic scripts: this is why the Flash-Lite normaliser exists. Whether the normaliser fixes it on real questions is **NOT VERIFIED**. |
| B5 Informal / misspelled (4) and code-mixed (2), raw | informational | top 5 1/4 and 1/2 | INFO | same |
| B5 Unsupported rows (8) stopped by the gate, raw | all stopped | 6/8 | **FAIL-IF-ALONE** | Two rows pass the gate with topical neighbours (an English unsupported-contact-detail question and a Hinglish unsupported-promise question). The gate alone cannot stop them: the answer step's `not_found`/grounding verdict is the second line, and it is **NOT VERIFIED** with the real answer model. |

## C. Multilingual (English, Telugu, Tenglish, Hindi, Hinglish, code mixing, misspellings)

| Test case | Expected | Actual | Status |
|---|---|---|---|
| Language detection, normalisation to English, entity preservation, response language, explicit language request: logic with scripted models | per spec | 54 offline understanding tests pass | PASS (logic only) |
| Live Flash-Lite understanding on invented multilingual text | normalised English, entities kept | passed in earlier live runs (invented text; see `docs/GEMINI_VERIFICATION.md`) | PASS (invented text) |
| Same on real FAQ-derived multilingual questions | normalised, correct FAQ retrieved | not run | **NOT VERIFIED** |
| Final answer written in the user's language with the real answer model | correct language, FAQ-faithful | not run | **NOT VERIFIED** |
| Naturalness of the fixed Telugu/Hindi/Tenglish/Hinglish texts and the draft evaluation sheet | native review | not done | **PENDING** |

## D. Memory

| Test case | Expected | Actual | Status |
|---|---|---|---|
| Follow-up references, first/second product ordinals, unresolvable reference asks for clarification | per spec | 39 reference + 54 understanding + 130 API offline tests pass (scripted models) | PASS (logic only) |
| Sliding window (10 turns), 30-minute idle expiry, cap, eviction | per spec | 58 session + 11 session-flow tests pass | PASS |
| Session reset ("New conversation"), session isolation | per spec | covered in API/session/UI tests; UI storage and reset checked in the browser | PASS |
| Follow-ups and comparisons with the real normaliser and answer model on the real FAQ | correct | not run | **NOT VERIFIED** |

## E. Grounding

| Test case | Expected | Actual | Status |
|---|---|---|---|
| Supported / unsupported price and warranty, missing specification, incomplete and contradictory evidence | grounded answer, partial, fallback or conflict | 60 answering + 16 fallback offline tests with scripted models pass (invented KB, including an FAQ that carries an injected instruction) | PASS (logic only) |
| Same with the real answer model `gemini-3.8-flash` | no invented facts | not run | **NOT VERIFIED** |

## F. Widget

| Test case | Expected | Actual | Status |
|---|---|---|---|
| Launcher, open/close, desktop/tablet/mobile sizes, no horizontal overflow | works | 75 browser checks pass | PASS |
| Host-site isolation, both directions, aggressive CSS host page | no leakage | 41 browser checks pass; mutation check (removing `all:initial`) failed 4 checks as intended | PASS |
| Backend unavailable / network error / timeout / rate limit / quota friendly messages | friendly text, input kept | covered in the 75 + 41 checks and 158 unit tests | PASS |

## G. Security

| Test case | Expected | Actual | Status |
|---|---|---|---|
| Missing API key | service starts, `ready:false`, chat 503 with a friendly message, no traceback | confirmed on a real process | PASS |
| Invalid requests (bad JSON, wrong type, empty) | 422 with a friendly error | 422 | PASS |
| Excessively long input | 1001 characters: 422 `message_too_long`; 17 KB body: 413 | 422 and 413 | PASS |
| Unauthorised origin | no `Access-Control-Allow-Origin`, preflight 400 | confirmed (`https://evil.example`) | PASS |
| Origin configuration | exact https origins, http only for localhost, no wildcards/paths/IPs | 42 validator cases pass | PASS |
| Rate limiting | 20 requests per 60 s per address, then 429 with `Retry-After` | request 21 got 429, `Retry-After: 60` | PASS |
| Rate limiting behind a load balancer | per visitor | keyed on the TCP peer: **would be per balancer**. Out of scope for the local demo; must be fixed before any deployment behind a proxy | **KNOWN LIMIT (deployment only)** |
| Prompt injection: hostile text stays data (inside the JSON document, never in the system instruction), no key/instruction echo, only known statuses and FAQIDs returned | hold | 12 new offline tests pass (5 attack strings, English, Hindi, Telugu-in-Latin, JSON/role forgery) | PASS (plumbing only) |
| Prompt injection against the real answer model | model refuses | not run | **NOT VERIFIED** |
| Secret exposure | key absent from responses, headers, logs, `/health`, errors, bundles | key never appears (offline test with a deliberately leaky provider error); `widget.js` contains no key | PASS |
| `/docs` hidden in production | 404 | 404 in tests with `ENVIRONMENT=production`; 200 in development (as configured locally) | PASS |

## Deployment preparation status

| Item | Status |
|---|---|
| Backend Dockerfile | built; ran with the real FAQ ingested inside the container; `/health` ready; greeting answered |
| Widget production bundle | built (`npm run build:widget`) |
| Environment variable documentation | `docs/ENVIRONMENT.md`, README |
| AWS and S3/CloudFront instructions | widget hosting written in README; backend AWS instructions pending the owner's setup details |
| HTTPS-ready API, production CORS | CORS validator accepts exact `https://` origins; the real origins are **not decided yet** |
| Deployed health/chat/widget checks | **OUT OF SCOPE** (nothing deployed; prototype and demo) |

## Open issues for the owner

1. Real answer model unavailable: all full-answer-path groups (C, D, E, G-injection) stay NOT VERIFIED.
2. One paraphrase miss (B3, FAQ053) and two unsupported rows that pass the gate (B5): need the answer-step second line verified live.
3. Rate limiting behind a load balancer (see G): matters only if the prototype is ever deployed.
4. The relevance threshold (0.65) is preliminary: tuned on English queries, thin margin (0.625 vs 0.663).
5. Native-speaker review is pending for all non-English texts.
6. Production origins and domains are out of scope for the prototype; nothing deployed.
7. Demo on the free tier: with the privacy switch off, questions that match a FAQ return a friendly 503, so the live demo covers greetings, thanks, the out-of-scope fallback, the widget and isolation (README demo script, run 2026-12-09: 4 assistant messages as expected, host button unaffected, no console errors).
