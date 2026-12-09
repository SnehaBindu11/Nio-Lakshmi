# Nio Lakshmi — MVP 1.0

Multilingual FAQ chatbot widget, answering only from an authorised Excel FAQ.
Authoritative documents: `PROJECT_SPEC.md`, `IMPLEMENTATION_PLAN.md`, `CLAUDE.md`.

**Current status:** Phases 1-4 implemented; Phase 5 (Gemini Flash-Lite query understanding) implemented and committed; Phase 6 (grounded answers with Gemini Flash) committed with live tests pending; Phase 7 (session memory and sliding window) implemented and verified (see below). No chatbot logic yet. See the tracker in `IMPLEMENTATION_PLAN.md`.

## Prerequisites
Python 3.13, Node.js 22, npm 10, Git. (Docker is needed from Phase 11.) Details: `docs/ENVIRONMENT.md`.

## Backend (FastAPI)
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

## Frontend (React + Vite + Tailwind)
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

## Configuration
`backend/.env.example` lists every setting named in the spec; `APP_NAME`, `ENVIRONMENT`, `FAQ_FILE_PATH`, `FAQ_SNAPSHOT_PATH`, `EMBEDDING_MODEL_NAME`, `EMBEDDING_MODEL_REVISION` (not named in the spec; added for reproducibility), `CHROMA_PERSIST_DIRECTORY`, `CHROMA_COLLECTION_NAME` and `RETRIEVAL_TOP_K`, `RRF_K`, `BM25_INDEX_PATH` (not named in the spec), `GEMINI_API_KEY`, `GEMINI_NORMALIZER_MODEL`, `GEMINI_ANSWER_MODEL`, `GEMINI_TIMEOUT_SECONDS`, `GEMINI_DEADLINE_SECONDS`, `GEMINI_MAX_ATTEMPTS`, `GEMINI_NORMALIZER_THINKING_LEVEL`, `MAX_MESSAGE_LENGTH` (provisional 1000), `MAX_CONVERSATION_TURNS`, `GEMINI_ANSWER_THINKING_LEVEL`, `GEMINI_PAID_TIER_CONFIRMED`, `ANSWER_MAX_EVIDENCE`, `FALLBACK_MESSAGES_PATH`, `SESSION_EXPIRY_MINUTES`, `SESSION_MAX_COUNT` and `SESSION_CLEANUP_INTERVAL_SECONDS` are read today. `FAQ_SNAPSHOT_PATH` is an addition not named in the spec (see the Phase 2 report).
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
- FastAPI serves `/docs` by default; decide in Phase 8 whether to disable it in production.
- Starlette's test client warns it prefers `httpx2`; not adopted (would be a new dependency).
