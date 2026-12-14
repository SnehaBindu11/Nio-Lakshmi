# Nio Lakshmi: MVP 1.0 (prototype and demo, free tier)

A multilingual FAQ chatbot widget that answers **only** from an authorised Excel FAQ. Authoritative documents: `PROJECT_SPEC.md`, `IMPLEMENTATION_PLAN.md`, `CLAUDE.md`. Test results: `docs/TEST_REPORT.md`.

**Status (2026-12-09):** Phases 1-10 are complete; Phase 11 is finished as **a local prototype and demo on the Gemini free tier**. There is no AWS deployment and no production domain (owner decision): hosting, production origins and proxy-header handling are deliberately out of scope for now.

## Read this first: what the demo can and cannot do on the free tier
`GEMINI_PAID_TIER_CONFIRMED` stays `false`. That switch is a privacy lock: on the free tier Google may use submitted content to improve its products, so the backend **never sends FAQ text to Gemini** while it is false.

| Works now (verified) | Does not work while the switch is false |
|---|---|
| Widget on a separate host page, launcher, open/close, New conversation, mobile layout, style isolation | Any question that finds a matching FAQ gets a friendly "I'm having trouble answering right now" message (HTTP 503, by design), because the answer step needs the FAQ text |
| Greetings and thanks in 5 language styles (fixed replies, no model call) | Real FAQ answers in English/Telugu/Hindi/Tenglish/Hinglish |
| Out-of-scope questions get the safe "I couldn't find a confirmed answer" fallback (Flash-Lite sees only the user's question) | Follow-up questions about earlier answers |
| Retrieval itself (real FAQ, real index: `scripts/run_evaluation.py`) | |

Real FAQ answers need two things the owner has not enabled: `GEMINI_PAID_TIER_CONFIRMED=true` (a billing and privacy decision) **and** a responding `gemini-3.8-flash` (its last attempt timed out; free-tier limit is 20 requests a day). Until then the full answer path with the real model is **not verified**. See `docs/TEST_REPORT.md`.

## Prerequisites
Python 3.13, Node.js 22, npm 10, Git, a Gemini API key (free tier is enough for the demo). Docker is optional (see the Docker section). Details: `docs/ENVIRONMENT.md`.

## Quick start: run the demo locally
```bash
# 1. Backend
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env          # then put your key in GEMINI_API_KEY; never commit .env
# keep GEMINI_PAID_TIER_CONFIRMED=false; allow the demo page's origin in .env:
#   FRONTEND_ALLOWED_ORIGINS=http://localhost:4000,http://localhost:5173
cd .. && backend/.venv/bin/python scripts/ingest_faq.py     # reads data/FAQ.xlsx, builds the indexes
cd backend && uvicorn app.main:app --port 8000               # single worker; check: curl localhost:8000/health -> "ready":true
```
```bash
# 2. Demo host website with the embedded widget (second terminal)
cd frontend && npm install && npm run demo                   # builds the widget, serves http://localhost:4000
```
Open http://localhost:4000. The page is a fictional customer website; the chat launcher is the widget, loaded by one tag:
`<script src="widget.js" data-api-url="http://localhost:8000" defer></script>`

For development of the chat UI alone: `cd frontend && npm run dev` (http://localhost:5173).

## Demo script (about 5 minutes, fits the free tier)
Uses at most **2 Flash-Lite calls and 0 answer-model calls**, far inside the 20-a-day limit. Every step was run on 2026-12-09 and behaved as described.
1. Open http://localhost:4000. Click the host page's own button: it counts, so the page works normally. Scroll: the launcher stays in the corner.
2. Open the chat. A welcome message in English, Telugu, Hindi, Tenglish and Hinglish appears.
3. Type `hello` -> fixed greeting (no model call). Type `thanks` -> "You're welcome!..." (no model call).
4. Type `What is the weather in Hyderabad today?` -> the safe fallback: no confirmed answer, contact company support (1 Flash-Lite call, no FAQ text sent).
5. Click **New conversation** -> the chat clears and starts a new session.
6. Narrate isolation: the widget's fonts and colours match whatever the host page does; `docs/TEST_REPORT.md` section F, produced by `NODE_PATH=$(npm root -g) node frontend/e2e/widget.mjs`, proves it on a deliberately hostile page.
7. Narrate retrieval: `backend/.venv/bin/python scripts/run_evaluation.py` (no Gemini calls) prints the real FAQ results: all 80 questions retrieve their own FAQ first.

**Real FAQ answers (only after the owner sets the switch and the answer model responds):** a private script of 8 questions that use 8 of the 20 daily answer calls (and avoid the known weak cases) is kept in `data/review/DEMO_SCRIPT_real_faq.md` (git-ignored: it contains FAQ text). Do not use it while the switch is false.

**Known weak questions to avoid in any live demo:** (1) the paraphrase of FAQ053 (not found in the top 5); (2) unsupported questions that sound close to a topic, such as asking for an unlisted contact detail or an unlisted promise: the relevance gate lets them through and only the (unverified) answer step would stop them; (3) Telugu or Hindi script questions about FAQs (retrieval on the raw text is weak; the normaliser's effect on real questions is unverified); (4) follow-ups like "what about the second one?" on real FAQ answers.

## Architecture
Browser widget (Web Component + Shadow DOM, React inside) -> `POST /api/v1/chat` -> FastAPI backend: session memory (in memory, last 10 turns, 30 minutes idle) -> Gemini Flash-Lite query understanding (language, normalised English query, entities) -> hybrid retrieval (MiniLM embeddings + ChromaDB, BM25, Reciprocal Rank Fusion) -> relevance gate (distance <= 0.65, preliminary) -> Gemini Flash grounded answer from the FAQ evidence (or the safe fallback). Greetings and thanks are answered with fixed replies and no model call. All Gemini calls happen in the backend; the browser never sees the key.

## Technology stack
Frontend: React 19, TypeScript, Vite, Tailwind CSS 3.4 (not 4.x, see Decisions), Web Components, Shadow DOM. Backend: Python 3.13, FastAPI, Pydantic, Uvicorn. AI: `gemini-3.5-flash-lite` (understanding), `gemini-3.8-flash` (answers) through the Interactions API. Retrieval: `sentence-transformers/all-MiniLM-L6-v2`, ChromaDB, rank-bm25, RRF. Data: Pandas, OpenPyXL. Container: Docker.

## Environment variables
Full list under Configuration below and in `backend/.env.example`. The ones you will touch: `GEMINI_API_KEY`, `GEMINI_PAID_TIER_CONFIRMED` (leave `false`), `FRONTEND_ALLOWED_ORIGINS` (exact origins; `http://localhost:4000` for the demo page), `FAQ_FILE_PATH`, `RATE_LIMIT_REQUESTS`.

## Testing
```bash
cd backend && source .venv/bin/activate && pytest                 # 656 offline tests (invented data, scripted models)
cd frontend && npm test && npx tsc -b                             # 168 unit tests, type check
NODE_PATH=$(npm root -g) node frontend/e2e/run.mjs                # 75 browser UI checks (needs `npm run dev` + backend)
NODE_PATH=$(npm root -g) node frontend/e2e/widget.mjs             # 46 host-page isolation and motion checks (needs `npm run build:widget`)
backend/.venv/bin/python scripts/run_evaluation.py                # FAQ + retrieval evaluation on the real FAQ, no Gemini calls
```
Playwright is a global tool, not a project dependency. Live Gemini tests (`backend/tests/live`) are deselected by default and use invented text only.

## Website integration (for later)
Build `cd frontend && npm run build:widget` -> `frontend/dist-widget/widget.js`, then add `<script src="..." data-api-url="https://YOUR-API" defer></script>`. Options and isolation details are in the Embeddable widget section. Production hosting, domains and CORS origins are **not decided** and nothing is deployed.

## Troubleshooting
| Symptom | Cause and fix |
|---|---|
| Widget shows "I can't reach the server right now" | Backend not running, or the page's origin is not in `FRONTEND_ALLOWED_ORIGINS` (restart the backend after editing `.env`; check the browser console) |
| `/health` says `"ready": false` | Missing/invalid `GEMINI_API_KEY`, or no index: run `scripts/ingest_faq.py` and restart |
| Every real question gets "I'm having trouble answering right now" | Expected while `GEMINI_PAID_TIER_CONFIRMED=false` (see the table above) |
| "Too many requests" after about 20 messages in a minute | The rate limit (20 per 60 s per address): wait the shown seconds |
| Daily-limit message | Free-tier quota used up; it resets daily |
| Widget does not appear | `data-api-url` missing or invalid (console shows `[Nio Lakshmi] not started: ...`) |

## Backend (FastAPI) reference
```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env        # then edit; never commit .env
uvicorn app.main:app --reload --port 8000
```
Check: `curl http://127.0.0.1:8000/health`

Tests:
```bash
cd backend && source .venv/bin/activate && pytest
```

## Frontend (React + Vite + Tailwind) reference
```bash
cd frontend
npm install
npm run dev        # http://localhost:5173
npm run build      # type-check + production build into dist/
```

## Updating the FAQ (ingestion)
The FAQ is an Excel file (`.xlsx`) with a header in **row 1** of the **first sheet** and exactly these columns: `FAQID`, `Query`, `Answer` (leading/trailing spaces in header names are tolerated; names are case-sensitive; column order does not matter; extra columns are ignored with a warning).

1. Replace `data/FAQ.xlsx` (or point `FAQ_FILE_PATH` elsewhere).
2. Validate without changing anything:
   ```bash
   backend/.venv/bin/python scripts/ingest_faq.py --check
   ```
3. Ingest (updates the validated snapshot `data/faq_snapshot.json`):
   ```bash
   backend/.venv/bin/python scripts/ingest_faq.py
   ```
4. The same command then builds both retrieval indexes (ChromaDB semantic + BM25 keyword) from the validated snapshot. Each only rebuilds when the FAQ content, model/revision or tokenizer changed. **Restart the backend afterwards** (the backend does not hot-reload the index).

Options: `--check` (validate only, touches neither snapshot nor index), `--skip-index` (snapshot only), `--force-reindex` (rebuild even if current). Exit code 1 means validation or indexing failed; the previous snapshot and index are left in place.

Behaviour: every invalid row fails the whole ingestion, and all problems are listed with Excel row numbers (empty FAQID/Query/Answer, duplicate FAQIDs, unsupported cell types, missing or duplicated columns, unreadable or non-.xlsx files). A failed run **never modifies** the previous snapshot. The snapshot is written atomically (temp file then replace). Query and Answer text is stored exactly as in the Excel file (not trimmed or rewritten); only FAQID is stripped of surrounding spaces. Blank rows are skipped and reported. Exit code is 0 on success, 1 on failure. The report prints counts, row numbers and FAQIDs only, never FAQ text.
Limits: `.xls` and CSV are not supported; formulas without a saved value are read as empty; only the first sheet is read; duplicate FAQIDs are matched exactly (case-sensitive).

## Retrieval index (Phase 3)
- **Embeddings:** `sentence-transformers/all-MiniLM-L6-v2`, 384 dimensions, CPU, pinned to revision `1110a243fdf4706b3f48f1d95db1a4f5529b4d41` (weights SHA-256 `53aa51172d142c89d9012cce15ae4d6cc0ca6895895114379cacb4fab128d9db`, verified 2026-12-08). The same whitespace-normalising `prepare_text` is applied to FAQ questions and to queries. Only the FAQ **question** is embedded; the answer is stored unchanged as metadata.
- **ChromaDB 1.5.9**, persistent in `CHROMA_PERSIST_DIRECTORY` (default `backend/chroma_db`, git-ignored), cosine distance (distance 0 = identical, 2 = opposite; similarity = 1 - distance). Telemetry is disabled.
- **`embedding_function=None` on every collection call.** ChromaDB's default embedder would otherwise silently use a different model.
- **Safe re-indexing:** each build creates a new collection, verifies every ID, question and answer against the snapshot, then swaps it in. ChromaDB silently ignores duplicate-ID adds, so duplicate safety comes from this fresh-build design. A failure at any step leaves the previous index in place. Nothing rebuilds the index during a chat request. A hard process kill during the final rename could leave no index; rerun the ingestion command to recover.
- **Model files** are downloaded by `sentence-transformers` on first use into the Hugging Face cache (`~/.cache/huggingface`, about 90 MB), outside the repository. In a container the first start needs `huggingface.co` and `*.hf.co`.
- **Observed behaviour (not a threshold):** a read-only check with the real FAQ and 7 hand-written queries gave top-1 distances of 0.05-0.25 for in-scope questions and 0.70-0.84 for unrelated ones. Semantic rank 1 is also not always right (a synthetic test documents a case where the correct FAQ was rank 2). The relevance gate is therefore NOT set yet; it must be calibrated on the evaluation dataset, after BM25/RRF (Phase 4).

## Keyword search and fusion (Phase 4)
- **BM25:** `rank-bm25` 0.2.2, `BM25Okapi` with library defaults (k1=1.5, b=0.75), built over the FAQ **questions** only. The tokenised questions are persisted by the ingestion command in `BM25_INDEX_PATH` (JSON, git-ignored, no pickle) together with the FAQ content fingerprint; BM25 statistics are recomputed on load. The loader verifies format, tokenizer, content fingerprint and token consistency, and refuses a tampered or outdated file.
- **Tokenizer** (`lower-word-stop-v1`): lowercase, Unicode word characters, a small fixed English stopword list removed; numbers and abbreviations kept. Why stopwords: without them "How can I pay?" matched "How can I track my order?" on function words alone, and RRF rewarded that false keyword evidence. Evidence: 42 hand-labelled queries on the real FAQ gave RRF hit@1 38/42 with stopword removal vs 37/42 without (hit@3 41 vs 42). That is a one-query difference and is **not** statistically meaningful; the choice rests on the failure mode and must be re-validated on the formal evaluation dataset. Plural folding was tried and did not help.
- **A FAQ is a keyword match only if it shares at least one token with the query.** BM25 scores are used only for ordering: rank-bm25 returns zero or negative scores for genuinely matching terms on very small corpora, so "score > 0" would silently drop real matches. Queries with no shared word return no keyword candidates.
- **RRF:** `score = sum(1 / (k + rank))`, k = `RRF_K` (60), ranks 1-based from list position, deduplicated by FAQID (a repeated ID counts once at its best position). Exact ties: better semantic rank, then better keyword rank, then FAQID, so output is deterministic. The two lists must carry identical question/answer text for an ID, otherwise `InconsistentResultsError`. **The RRF score is a ranking aid, not a probability or confidence** (a FAQ found by one list only scores about 0.016 whether or not it is relevant).
- **`HybridRetriever.retrieve(query)`** returns the semantic list, keyword list and fused list (up to 10 + 10, so at most 20 fused) for inspection. It refuses to start if the two indexes were built from different FAQ content or model. It never rebuilds an index and embeds the query exactly once.
- **Observed limits (real FAQ, details omitted from this public repository):** hybrid retrieval widens recall but does not guarantee rank 1. In a read-only check, the best FAQ for one query was semantic rank 7 and keyword rank 1, and fused to rank 2. Downstream steps must therefore look at several top candidates, and a calibrated relevance gate is still required. Semantic distances can print as `-0.00` for an identical question (float32 rounding).

## Gemini query understanding (Phase 5)
- **One wrapper module:** `backend/app/llm/gemini_client.py` is the ONLY file that imports the Gemini SDK (`google-genai` 3.8.0, Interactions API). Everything else uses the provider-neutral interface in `app/llm/base.py` (`LLMClient.generate(LLMRequest) -> LLMResponse`), so switching to another API style is a one-file change.
- **Calls are stateless** (`store=False`): conversation memory stays in our backend. No `temperature/top_p/top_k` (deprecated for these models). Same model only, never a fallback model. Retry policy and a hard total deadline are explicit (`GEMINI_MAX_ATTEMPTS`, `GEMINI_TIMEOUT_SECONDS`, `GEMINI_DEADLINE_SECONDS`); errors are mapped to `LLMTimeoutError`, `LLMProviderError(kind=...)`, `LLMInvalidResponseError`, `LLMModelMismatchError`. Settings reject model ids that the provider silently re-routes. Logs contain metadata only, never prompts, answers or the key.
- **Service:** `app/understanding/QueryUnderstandingService.understand(message, history)` makes exactly **one** model call per user message and returns `original_query` (always the real input, never from the model), `detected_language`, `normalized_query`, `entities`, `response_language`, `language_requested_explicitly`, `needs_clarification` and `clarification_question`. The history is trimmed to the last `MAX_CONVERSATION_TURNS` turns. User text and history travel inside a JSON document and are declared untrusted data (prompt-injection defence).
- **Validated in code, not trusted:** schema check; length limits; every number in the user message (also Telugu/Devanagari digits, thousands separators ignored, ordinals like "2nd" exempt) and every model code such as "X-450" must survive in `normalized_query`; script-based correction of contradictory language labels (Telugu/Devanagari script wins; a Latin-letter message cannot be "Telugu"/"Hindi"); `response_language` equals the detected language unless the user explicitly asked otherwise. Unusable output raises `InvalidUnderstandingError`.
- **Few-shot examples** (13) use an invented store ("Zento") and live in `app/understanding/prompts.py`. Their Telugu/Hindi/Tenglish/Hinglish sentences were written by an AI assistant and **still need native-speaker review**.
- **Tests:** `pytest` (offline, 236 tests, includes the real SDK against a local fake server). Live tests call the real API with synthetic text only and are off by default: `RUN_LIVE_GEMINI=1 pytest -m live tests/live` or `python -m tests.live.run_eval dev|heldout`. Results and measured latency/cost: `docs/GEMINI_VERIFICATION.md`.
- **Friendly errors:** `app/api/errors.py` maps every failure to a safe JSON body `{status, error_code, message, retryable}` with a message in the user's language (English, Telugu, Hindi, Tenglish, Hinglish; `app/api/user_messages.py`, wording awaiting native review). When the hard deadline (`GEMINI_DEADLINE_SECONDS`, default 20 s) hits, the API returns HTTP 504 `ai_timeout` with "Sorry, this is taking longer than expected. Please try again in a moment." Rate limits give 429 + `Retry-After`, provider outages 503, unusable model output 502, anything else a generic 500 with no stack trace. Details go to the server log only. The chat endpoint (Phase 8) will pass the user's language to `to_error_response`.
- **Not done / pending:** evaluation on real FAQ-topic questions with native-reviewed wording (blocked until the key's tier is confirmed paid); long (10-turn) histories live; Phase 6 (`gemini-3.8-flash`, which does not support `minimal` thinking) is untouched.

## Grounded answer generation (Phase 6)
- **Service:** `app/answering/AnswerService.answer(question, response_language, evidence, history)` makes **one** call to `GEMINI_ANSWER_MODEL` (`gemini-3.8-flash`, thinking level `low`; `minimal` is not supported by this model). `evidence` are retrieved FAQ records (`EvidenceFAQ.from_candidate(...)`), at most `ANSWER_MAX_EVIDENCE` (5), de-duplicated by FAQID, in rank order. FAQ text, the question and the history travel inside one JSON document and are declared untrusted data.
- **The model returns** `{status, answer, used_faq_ids}` with `status` = `answered` | `partial` | `not_found` | `conflict`; `used_faq_ids` is constrained to the supplied ids by an enum in the JSON schema.
- **Verified in code, not trusted:** every cited id must be in the evidence; `answered`/`partial` need a non-empty answer and at least one cited FAQ; every **number, e-mail address and link in the answer must appear in the cited FAQ text** (or in the user's own question): invented prices/phone numbers/contacts are rejected, and numbers that exist only in the conversation history do **not** count as evidence; the answer's script must match the requested language (Telugu script, Devanagari, or Latin letters); length limit. A failed check raises `InvalidAnswerError` (reason code, no text), which the API reports as a friendly 502; there is no second model call.
- **`not_found` and `conflict` never use model-written text.** The configured message for the user's language is returned (`app/answering/fallback.py`; English text from the specification; Telugu, Hindi, Tenglish and Hinglish versions awaiting native review). They contain no contact details and never claim that a request was submitted. Override per kind and language with a JSON file via `FALLBACK_MESSAGES_PATH`, for example `{"fallback": {"English": "..."}, "conflict": {"Hindi": "..."}}`; invalid files fail loudly. No evidence at all gives the fallback **without any model call**.
- **Privacy switch (fail-closed):** FAQ content is sent to Gemini only if `GEMINI_PAID_TIER_CONFIRMED=true`; the default is `false` and the service raises `PaidTierNotConfirmedError` (the API shows a generic "unavailable" message). Set it only after confirming the key's billing tier is paid.
- **Tests:** offline 339 tests (answer service, validation, fallback, quota handling) with mutation checks. Live evaluation (`python -m tests.live.run_eval_answers dev|heldout`, 36 invented cases) is **pending**: the free-tier daily quota for `gemini-3.8-flash` (20 requests per day) was used up; see `docs/GEMINI_VERIFICATION.md`.
- **Not verified yet:** real answer quality of `gemini-3.8-flash` (language, partial answers, conflicts, injection resistance), its latency and its thinking-token usage.

## Session memory and the sliding window (Phase 7)
- **Module:** `app/sessions/` (`SessionManager`). Python in-memory storage only: no Redis, no database, nothing written to disk.
- **What is stored, where, until when.** Per session: an unguessable id (192-bit, `secrets.token_urlsafe(24)`), activity time and the last `MAX_CONVERSATION_TURNS` (10) **complete** turns (user message, assistant reply, FAQ ids, entities). It lives only in the memory of the one backend process and is deleted when: the session is idle for `SESSION_EXPIRY_MINUTES` (30, provisional), it is reset or ended, it is evicted because `SESSION_MAX_COUNT` (5000) was reached (least recently active first; an addition for memory safety), or the process restarts. Logs contain only a short hash of the id, never the id or message text.
- **Window:** turns beyond the 10 most recent are dropped; `history()` returns copies, oldest first, and that same window is what query understanding and answer generation receive (`ConversationTurn`). Older turns are never included.
- **Resolving an id (`resolve`)**: no id -> new session; live id -> same session; unknown or expired but well-formed id -> a NEW session with a NEW server-generated id and `expired_previous=True` (so the widget can tell the user the conversation expired). The server never adopts an id chosen by the client (prevents session fixation). A malformed id raises `InvalidSessionIdError` (the API will answer 422).
- **Reset** clears the context but keeps the session and its id valid (`reset`); `end` deletes the session. Whether the "new conversation" button should also obtain a new id is a Phase 8/9 decision (spec 8.1 and 9.3 can be read either way).
- **Expiry** is an idle timeout measured from the last chat request or recorded turn (reading history does not extend it). `cleanup_expired()` plus the `run_cleanup_loop` background task (started by the app in Phase 8) remove idle sessions; expired sessions are also deleted lazily on access.
- **Order of operations (Phase 8 will follow it):** `resolve` -> `session_lock(id)` -> `history` -> understand -> (clarify or retrieve and answer) -> `record_turn` only after a reply exists. A failed message (timeout, invalid model output) records nothing. A clarification question IS recorded, so "I mean the second product" has context. `session_lock` serializes messages of the same session (double-sent messages); different sessions never block each other.
- **Single worker only.** Sessions are lost on restart and are not shared between processes. `ensure_single_worker()` refuses to start when `WEB_CONCURRENCY` is greater than 1; the run command must also not pass `--workers`. This is an accepted MVP limitation.
- **Memory is context, not a fact source:** an earlier assistant reply never authorizes a number; the answer validator rejects numbers that exist only in the history (tested end to end).
- **Tested:** 70 session tests (identity, window exact sizes 1/9/10/11/15/100, eviction, expiry to the second, isolation, reset, capacity, locks, threads, cleanup loop, logging, mixed-language round trip) and 11 flow tests wiring sessions into the real understanding and answer services with scripted models; mutation-checked. **Live (3 Flash-Lite calls, invented text):** a real model resolved "the second one" from session history; after 10 more turns pushed the list out of the window, and after a reset, it asked for clarification.
- **Ordinal rule (found live, then tightened 2026-12-09):** with numbered filler messages the `qu-v1` prompt resolved "the second one" to "store 1". Prompt `qu-v2` now says ordinals refer ONLY to items the assistant listed in its MOST RECENT reply, otherwise ask. A targeted live check (9 Flash-Lite calls) fixed that case and kept every regression case (pronoun, Hindi ordinal, attribute reference, ambiguous pronoun, "the last one") passing, but the model still resolved an ordinal against a list from one turn earlier. That is now enforced in code (`app/understanding/references.py`): if the message contains an ordinal word (five language styles) and the model resolved it to an item the most recent assistant reply does not mention, the result becomes a clarification request in the user's language. The rule can only turn an answer into a question; against 68 stored real model outputs it triggered only on the intended case. Remaining limits: the ordinal vocabulary is small and unreviewed by a native speaker; a model-resolved item written differently from the reply text (e.g. translated) would cause an unnecessary clarification; the full 65-case live suite was NOT re-run on `qu-v2` (quota/cost), only the targeted 9.

## Chat API (Phase 8)
Run (single worker only; sessions are in memory): `cd backend && source .venv/bin/activate && uvicorn app.main:app --host 127.0.0.1 --port 8000` (do not use `--workers`; `WEB_CONCURRENCY` above 1 makes startup fail). Startup loads the embedding model and the persisted indexes (about 5-10 s). `GET /health` returns `{"status","app","version","ready"}`; `ready` is false (and chat answers a friendly 503) until the indexes, key and models are usable. `/docs` exists only when `ENVIRONMENT=development`.

| Endpoint | Purpose |
|---|---|
| `POST /api/v1/chat` | body `{"message": "...", "session_id": "..."?}` returns `{"session_id","answer","detected_language","status","faq_ids","session_expired"}` |
| `POST /api/v1/sessions/reset` | body `{"session_id": "..."?}` deletes the old conversation and returns a **new** `session_id` (`{"status":"reset","session_id","previous_session_found"}`): this is the "New conversation" action |
| `GET /health` | liveness and readiness |

`status` is one of `answered`, `partial`, `fallback` (no confirmed answer: nothing relevant, or the answer step found no support), `conflict` (contradicting FAQs, predefined message), `clarification` (an unresolved reference, the user is asked which item) or `smalltalk` (a greeting or thanks). `faq_ids` lists the FAQs the reply is based on (empty for `fallback` and `clarification`). Errors always use `{"status":"error","error_code","message","retryable"}` with a friendly message in the user's language (never provider text, prompts, keys or stack traces): `ai_timeout` (504, the 20 s deadline), `ai_quota_exceeded` (503, daily Gemini limit: "I've reached my daily limit ... try again tomorrow", not retryable), `ai_busy` (429 + Retry-After), `ai_unavailable` (503), `ai_invalid_response` (502), `service_unavailable` (503, indexes/key missing), `rate_limited` (429 + Retry-After), `invalid_request` / `message_too_long` / `invalid_session_id` (422), `request_too_large` (413), `internal_error` (500).
- **Pipeline** (`app/chat/pipeline.py`): validate, resolve session, take the sliding-window history, one Flash-Lite call (language, normalized English query, references), clarification if a reference cannot be resolved, local MiniLM embedding, ChromaDB + BM25 retrieval, RRF, **relevance gate**, one Flash call with the evidence, record the turn. A failed message records nothing; messages of one session are processed one at a time.
- **Greetings and thanks** (`app/chat/smalltalk.py`): a message that CONSISTS of a known greeting or thanks phrase (English, Telugu script, Hindi script, Tenglish, Hinglish; punctuation, emoji, letter repetition and a trailing "ji"/"andi"/"nio" are ignored) gets a **fixed, configurable reply that invites a question** (`status: smalltalk`). No model call is made, nothing is sent to Gemini, it works while the paid switch is off or the models are down, and it is **not remembered in the session** (so "thanks" followed by "what about the second one?" still sees the real previous answer). Matching is exact, never by substring: "thanks, what is the price?" or "hello, is the K200 in stock?" go through the normal pipeline. "Bye" and other phrases are not covered and get the fallback. The phrase lists and the five greeting/thanks texts (kept in `app/answering/fallback.py`, overridable through `FALLBACK_MESSAGES_PATH` under the kinds `greeting` and `thanks`) were written by an AI assistant and **need native-speaker review** (the Hindi texts are deliberately gender-neutral; please check).
- **Relevance gate** (`app/chat/relevance.py`, `RELEVANCE_MAX_DISTANCE`, default 0.65): only candidates whose own semantic distance is within the threshold become evidence (at most `ANSWER_MAX_EVIDENCE`); if none qualifies, the fallback is returned **without any answer-model call**. RRF scores are never used as confidence. **PRELIMINARY calibration (2026-12-09)** with `scripts/calibrate_relevance.py` against the real local index (no Gemini calls): 52 in-scope English queries had a top-1 distance of at most 0.625 (the expected FAQ was in the semantic top-10 every time, top-1 correct 48/52) and 32 out-of-scope queries at least 0.663. At 0.65 all in-scope queries pass and all out-of-scope queries are rejected. **Limits:** the margin is thin (0.038); the queries were written by the AI assistant, in English, as a normalizer would write them (not real user traffic, not Hinglish/Tenglish, not native reviewed); greetings such as "Hello" and "Thanks" fall below the gate and get the fallback message; the threshold must be re-calibrated on the native-reviewed evaluation set. The answer step's `not_found` verdict and grounding checks are a second line of defence.
- **CORS:** explicit origins only, `FRONTEND_ALLOWED_ORIGINS` (default `http://localhost:5173,http://127.0.0.1:5173`). Settings **reject wildcards and any non-localhost origin at startup**; credentials are never allowed; methods GET/POST/OPTIONS; CORS headers also appear on 413/429/5xx responses. Production origins need the owner's approval and a code change.
- **Limits:** `MAX_MESSAGE_LENGTH` (1000, provisional) enforced with a friendly 422, `MAX_REQUEST_BYTES` (16 KB) enforced before parsing (also for chunked bodies), control characters rejected, rate limit `RATE_LIMIT_REQUESTS` per `RATE_LIMIT_WINDOW_SECONDS` (20 per 60 s) per client address, shared by chat and reset, in process (behind a proxy all users would share one address: configure before deployment).
- **Logs:** one JSON line per event on stdout with a fresh server-generated `request_id` (also the `X-Request-ID` header); timings, token counts, status and language only. Never message text, answers, FAQ text, session ids or the key (verified on a real server run).
- **FAQ ingestion** stays a controlled command (`scripts/ingest_faq.py`); there is deliberately **no** re-index endpoint. After re-ingestion restart the backend; startup logs a warning if the index does not match the snapshot.
- **Privacy switch:** while `GEMINI_PAID_TIER_CONFIRMED=false`, FAQ content is never sent to Gemini: questions that need FAQ evidence get a friendly 503, while fallback and clarification replies still work.
- **Tests:** 547 offline tests (91 API tests over the real MiniLM + ChromaDB + BM25 on an INVENTED knowledge base with scripted models, 6 tests of the real `build_pipeline`), mutation-checked. Real runs: a real Uvicorn server on localhost with the real FAQ index (health ready, 2 real Flash-Lite calls with no FAQ content: fallback and clarification, CORS, validation errors, 413, clean logs) and one end-to-end test through the HTTP app with real Gemini calls on an invented KB (see `docs/GEMINI_VERIFICATION.md`).
- **Not verified:** a full answer with the real `gemini-3.8-flash` (it was unavailable: HTTP 503 and a timeout today), real-FAQ answers (blocked by the privacy switch), behaviour under multi-user load, and any deployment concern (proxy headers, HTTPS).

## Chat user interface (Phase 9)
React 19 + TypeScript + Tailwind, in `frontend/`. Run `cd frontend && npm install && npm run dev` (http://localhost:5173; the backend must run on http://localhost:8000, set `VITE_API_BASE_URL` to change it). `npm test` runs the Vitest suite (158 tests with the widget), `npm run build` type-checks and builds. This phase is the React application on a development page; the embeddable widget is described in the next section.
- **What it does:** a floating robot launcher (bottom right) that stays on the page whether the chat is open or closed; a chat window with header, welcome message (English plus an invitation in Telugu, Hindi, Tenglish and Hinglish), user and assistant bubbles, a typing indicator, a message box (Enter sends, Shift+Enter inserts a newline, nothing is sent while a Telugu/Hindi input method is composing, character counter near the limit, over-limit messages cannot be sent) and a **New conversation** button that clears the chat at once, asks the backend for a new session id and uses it from then on (a reply that arrives late from before the reset is ignored). Closing and reopening the window keeps the conversation.
- **Friendly errors:** the backend's own friendly text is shown as it arrives, in the user's language: **timeout** ("Sorry, this is taking longer than expected...", with Try again), **daily limit** ("I've reached my daily limit...", no retry offered) and **rate limit** (message plus a live "You can send again in N s" countdown that blocks sending, then Try again). If the backend cannot be reached, or sends something unreadable, the browser shows its own friendly text in the language of the last reply. No technical wording, codes or provider names are ever shown. `Retry-After` is readable by the page only because the backend exposes it through CORS (tested).
- **Browser storage:** only the session id, in `sessionStorage` (lost when the tab closes). The conversation is never written to browser storage and is not restored after a reload; the backend holds it. No cookies are sent (`credentials: omit`) and no secrets exist in the frontend.
- **Safety and accessibility:** all text is rendered as plain text (a reply containing HTML or script is shown literally); dialog and live-region roles, labelled controls, Escape closes and returns focus to the launcher, decorative artwork hidden from screen readers, no two buttons share a name; 16 px input text (no iOS zoom), 44 px touch targets, reduced-motion respected.
- **Responsive:** full screen on phones, a 24 rem panel from 640 px up; the page never scrolls horizontally (long words and URLs wrap).
- **NioLoans design (brand navy + orange) and mascot:** artwork supplied by the owner, cropped from the official reference sheet and the promo video without changing the character: `nio-icon.webp` (launcher, header), `nio-happy.webp` (assistant message avatars), `nio-thinking.webp` (typing indicator), `nio-welcome.webp` (transparent waving mascot on the welcome screen), all in `frontend/src/assets/`. They are embedded in `widget.js` as data URIs (`?inline`), so no separate image hosting is needed (the bundle is about 309 kB, 116 kB gzip). Header: mascot, "NioLakshmi", an "Online assistant" line with a green dot that turns grey and reads "Offline" after the browser could not reach the server. Welcome screen: waving mascot, the greeting, the multilingual hint and optional suggested-question buttons. Launcher: mascot face, bobs gently while closed and grows on hover. The window fades and slides in and out; messages slide in; the typing indicator shows the thinking face. All motion is off with `prefers-reduced-motion`. `data-color` now tints the navy parts of the chat (header, user bubbles); the orange accent is fixed. The welcome greeting text was supplied by the owner and promises more than an FAQ bot can do (it answers only from the FAQ; it cannot recommend loans): consider softening it.
- **Verified:** 67 unit/component tests (mutation-checked); a real-browser run (`frontend/e2e/run.mjs`, Chromium via a globally installed Playwright, which is not a project dependency) on 1280x800, 768x1024, 390x844 and 320x568: no horizontal overflow with a 300-character word and a 200-character URL, launcher stays, header not truncated, touch targets, friendly error states, storage contents, New conversation, and a real round trip to the real backend (greeting, out-of-scope fallback, new session id; one Flash-Lite call).
- **Not verified:** rendering of Telugu and Hindi on real devices (this container only has a pixel-style fallback font for Telugu), real phones and real touch keyboards, Safari/Firefox, a full answer from real FAQ content (privacy switch and answer-model availability), and the Telugu/Hindi/Tenglish/Hinglish UI texts have not been reviewed by a native speaker (`frontend/src/i18n/strings.ts`, backend `app/api/user_messages.py`).

## Embeddable widget (Phase 10)
One script file, no host React, styles sealed in a Shadow DOM. Build: `cd frontend && npm run build:widget` -> `frontend/dist-widget/widget.js` (about 260 kB, 81 kB gzip, an anonymous IIFE: no global variable). `dist-widget/` is git-ignored (a build artefact).

Embed on any page:
```html
<script src="https://YOUR-CDN/widget.js" data-api-url="https://YOUR-API" defer></script>
```
| Attribute | Required | Meaning |
|---|---|---|
| `data-api-url` | yes | Backend base URL (absolute http/https, no credentials; query/hash dropped, trailing `/` stripped). Missing or invalid: the widget does **not** start and logs a `[Nio Lakshmi]` console error. `http://` on an `https://` page logs a mixed-content warning (browsers block it) except for localhost. |
| `data-position` | no | `bottom-right` (default) or `bottom-left` |
| `data-color` | no | Brand colour `#rgb`/`#rrggbb`; rejected (default kept, warning logged) if white text on it has contrast below 4.5:1 |
| `data-z-index` | no | 1..2147483647 (default 2147483000) |
| `data-suggestions` | no | Up to 4 suggested questions for the welcome screen, separated by `\|`, each at most 120 characters, plain text. Clicking one sends it as a normal message. Not set by default (FAQ questions must not be hard-coded into the repository), for example `data-suggestions="Question one?\|Question two?"` |

**How isolation works:** open Shadow DOM; `all: initial` on the widget root cuts inherited host properties; `rem` is converted to `px` at build time (host `html{font-size}` cannot rescale it); the custom element's own box is pinned with inline `!important` (zero size, fixed, no transform/filter/clip-path/contain); key events stop at the shadow root so host hotkeys do not fire while typing; styles go in via constructable stylesheet (fallback: `<style>` inside the shadow root). Nothing is added to the host `<head>`, `document.styleSheets`, `window`, or `fetch`/XHR. Loading the script twice mounts one widget.

**Tests:** `npm test` (168 Vitest tests incl. 92 for the widget). Real-browser host-page tests: `cd frontend && npm run build:widget && NODE_PATH=$(npm root -g) node e2e/widget.mjs` (Playwright is a global tool, not a dependency; optional `REAL_BACKEND=1` sends one greeting, no model call, to a backend started with `FRONTEND_ALLOWED_ORIGINS=http://localhost:4000`). It serves `e2e/host/clean.html` and `aggressive.html` (same page; the second adds RTL, `html{font-size:32px}`, `*`/`body *` rules on margin/padding/border/font/colour/letter-spacing/text-transform/transform/filter/clip-path/outline/animation, `all:unset` on button/div/svg/input, `.hidden/.flex/.fixed` and `[role]` collisions) and proves in both directions: widget computed styles, geometry and panel pixels are identical on both pages (mutation-checked: removing `all:initial` fails 4 checks); host styles, geometry, markup, head, globals, fetch/XHR, scroll and its own button/menu/form/click/hotkey behaviour are unchanged by the widget.

**Hosting (S3 + CloudFront, not yet provisioned or deployed):** upload `widget.js` to a private S3 bucket behind CloudFront (HTTPS). Use a versioned file name (e.g. `widget.1.0.0.js`) with `Cache-Control: public, max-age=31536000, immutable`, or a short cache on an unversioned name. The backend needs its own HTTPS URL for `data-api-url`.

**Known limits:**
- **CORS:** `FRONTEND_ALLOWED_ORIGINS` (comma-separated, exact matches) accepts `https://<domain>[:port]` for real websites and `http://` only for localhost. Wildcards, paths, credentials, IP addresses and plain-http real hosts are rejected at startup. `www.example.com` and `example.com` are different origins: list each. The production origins are not decided yet, so the default stays localhost-only.
- A host rule that puts `transform`, `filter` or `clip-path` on `<html>`/`<body>` themselves breaks every fixed-position element (and the host's own page); no widget can defend against that. The widget element itself is protected from rules targeting it.
- Strict host CSP: constructable stylesheets are used, with a `<style>` fallback that a CSP without `style-src 'unsafe-inline'` would block; the script and API hosts must also be allowed (`script-src`, `connect-src`).
- A host page that overflows horizontally on a phone widens the layout viewport, and the full-screen mobile chat then matches that wider viewport (any fixed element does); that is a host layout bug.
- Telugu/Hindi glyph rendering relies on the visitor's fonts; not verified on real devices.

## Docker (optional)
Backend image: `docker build -f backend/Dockerfile -t nio-lakshmi-backend .` (from the repository root; behind a TLS-inspecting proxy add `--secret id=cabundle,src=/path/ca-bundle.crt`, and on this project's cloud sandbox also `--network host`). The image holds code, pinned dependencies (CPU torch) and the MiniLM model; it holds **no** FAQ data, indexes or keys.
- Ingest inside the container: `docker run --rm -v /host/FAQ.xlsx:/data/FAQ.xlsx:ro -v nio-index:/data/index nio-lakshmi-backend python /app/scripts/ingest_faq.py` (the FAQ file must be readable by uid 10001, e.g. mode 644).
- Run: `docker run -d -p 8000:8000 --env-file backend.env -v /host/FAQ.xlsx:/data/FAQ.xlsx:ro -v nio-index:/data/index nio-lakshmi-backend` (single worker; never add `--workers`).
- Verified 2026-12-09 on the sandbox: image builds (733 MB compressed), ingestion of the real FAQ inside the container succeeds (80 records), `/health` reports `ready: true`, a greeting through `/api/v1/chat` returns the fixed reply with correct CORS headers. Not yet verified: any deployment to AWS.
- Rate limiting is keyed on the TCP peer address. Behind a load balancer every visitor would share the balancer's address, so one visitor could exhaust everyone's 20 requests/minute. Uvicorn's `--proxy-headers` is deliberately off until the real proxy chain and its trusted addresses are known (enabling it without that lets visitors spoof their address).

## Configuration
`backend/.env.example` lists every setting named in the spec; `APP_NAME`, `ENVIRONMENT`, `FAQ_FILE_PATH`, `FAQ_SNAPSHOT_PATH`, `EMBEDDING_MODEL_NAME`, `EMBEDDING_MODEL_REVISION` (not named in the spec; added for reproducibility), `CHROMA_PERSIST_DIRECTORY`, `CHROMA_COLLECTION_NAME` and `RETRIEVAL_TOP_K`, `RRF_K`, `BM25_INDEX_PATH` (not named in the spec), `GEMINI_API_KEY`, `GEMINI_NORMALIZER_MODEL`, `GEMINI_ANSWER_MODEL`, `GEMINI_TIMEOUT_SECONDS`, `GEMINI_DEADLINE_SECONDS`, `GEMINI_MAX_ATTEMPTS`, `GEMINI_NORMALIZER_THINKING_LEVEL`, `MAX_MESSAGE_LENGTH` (provisional 1000), `MAX_CONVERSATION_TURNS`, `GEMINI_ANSWER_THINKING_LEVEL`, `GEMINI_PAID_TIER_CONFIRMED`, `ANSWER_MAX_EVIDENCE`, `FALLBACK_MESSAGES_PATH`, `SESSION_EXPIRY_MINUTES`, `SESSION_MAX_COUNT`, `SESSION_CLEANUP_INTERVAL_SECONDS`, `RELEVANCE_MAX_DISTANCE`, `RATE_LIMIT_REQUESTS`, `RATE_LIMIT_WINDOW_SECONDS`, `MAX_REQUEST_BYTES`, `FRONTEND_ALLOWED_ORIGINS` and `LOG_LEVEL` are read today. `GEMINI_TIMEOUT_SECONDS` now defaults to 20 (equal to the deadline). `FAQ_SNAPSHOT_PATH` is an addition not named in the spec (see the Phase 2 report).
`frontend/.env.example` holds browser-visible settings only. Secrets (e.g. `GEMINI_API_KEY`) live only in `backend/.env`.

## Decisions and dependencies
- **Tailwind CSS 3.4.19, not 4.x.** Tailwind 4 relies on CSS `@property` rules, which browsers ignore inside Shadow DOM, risking a broken widget in Phase 10. Revisit only with evidence.
- Python deps pinned in `backend/requirements.txt` (runtime) and `requirements-dev.txt` (tests: pytest, httpx). Frontend deps pinned exactly in `frontend/package.json`.
- Phase 2 added `pandas` 3.1.2 and `openpyxl` 3.1.5 (both on the agreed stack) and their pinned dependencies (numpy, et_xmlfile, python-dateutil, tzdata). Test tooling is limited to pytest and httpx so far.
- Phase 3 added `torch` 2.15.0+cpu (CPU-only build from `https://download.pytorch.org/whl/cpu`; the PyPI Linux wheel is the multi-GB CUDA build), `sentence-transformers` 6.3.0 and `chromadb` 1.5.9, with all transitive dependencies pinned in `backend/requirements.txt` (verified to resolve in a fresh virtual environment). ChromaDB brings onnxruntime, grpcio, opentelemetry and kubernetes client libraries as hard dependencies; none runs as a separate service.
- Phase 5 (pre-implementation) added `google-genai` 3.8.0 (owner-approved; official SDK; brings `httpx2`, `google-auth`, `requests`, `tenacity`, `websockets`). Gemini model and API verification: `docs/GEMINI_VERIFICATION.md`.
- Phase 4 added `rank-bm25` 0.2.2 (pure Python, no further dependencies) and a shared atomic-write helper (`app/fsutil.py`).
- Phase 2 design choice: a validated JSON snapshot (`data/faq_snapshot.json`) is the protected last-known-good FAQ copy that Phase 3 will build the index from.

## Data
Everything in `data/` (FAQ.xlsx, the snapshot) and every real `.env` file are git-ignored and must stay out of version control.

## Known limitations / open items
- Network hosts needed: `huggingface.co` + `*.hf.co` (model download), `download.pytorch.org` + `download-r2.pytorch.org` (CPU torch), `ai.google.dev` redirecting to `aistudio.google.com` (Gemini docs), `generativelanguage.googleapis.com` (Gemini API). All verified reachable on 2026-12-08.
- Tests load the real MiniLM model (about 6 s once per run) and need it cached or downloadable.
- FastAPI's `/docs` is served only when `ENVIRONMENT=development` (hidden otherwise).
- Starlette's test client warns it prefers `httpx2`; not adopted (would be a new dependency).
- **Prototype and demo on the free tier.** Real FAQ answers are blocked by design while `GEMINI_PAID_TIER_CONFIRMED=false`; the answer model `gemini-3.8-flash` is unverified (timed out on the last attempt; free tier 20 requests a day). Everything that needs it is marked NOT VERIFIED in `docs/TEST_REPORT.md`.
- **Not done by owner decision:** AWS deployment, production domains and origins, proxy-header handling. The rate limiter counts per TCP address, so behind a load balancer it would be per balancer; do not deploy behind one before fixing that.
- Sessions are in memory: lost on restart, not shared across processes (single worker only).
- The relevance threshold (0.65) is preliminary (tuned on English queries, thin margin). One of 52 English paraphrases was missed in the top 5, and some unsupported questions pass the gate (see the test report).
- Telugu, Hindi, Tenglish and Hinglish texts (fixed replies, errors, UI labels, few-shot examples, evaluation questions) were written by an AI assistant and need native-speaker review. Telugu/Hindi rendering on real devices is unverified.
- The Gemini API key must be kept out of Git (`backend/.env` is ignored); `data/` (FAQ and indexes) is ignored too.
