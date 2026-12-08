# Nio Lakshmi — MVP 1.0

Multilingual FAQ chatbot widget, answering only from an authorised Excel FAQ.
Authoritative documents: `PROJECT_SPEC.md`, `IMPLEMENTATION_PLAN.md`, `CLAUDE.md`.

**Current status:** Phases 1-3 implemented (foundation, FAQ Excel ingestion, MiniLM + ChromaDB semantic index). No chatbot logic yet. See the tracker in `IMPLEMENTATION_PLAN.md`.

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
4. The same command then builds the retrieval index (ChromaDB) from the validated snapshot. It only rebuilds when the FAQ content, model or model revision changed. **Restart the backend afterwards** (the backend does not hot-reload the index).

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

## Configuration
`backend/.env.example` lists every setting named in the spec; `APP_NAME`, `ENVIRONMENT`, `FAQ_FILE_PATH`, `FAQ_SNAPSHOT_PATH`, `EMBEDDING_MODEL_NAME`, `EMBEDDING_MODEL_REVISION` (not named in the spec; added for reproducibility), `CHROMA_PERSIST_DIRECTORY`, `CHROMA_COLLECTION_NAME` and `RETRIEVAL_TOP_K` are read today. `FAQ_SNAPSHOT_PATH` is an addition not named in the spec (see the Phase 2 report).
`frontend/.env.example` holds browser-visible settings only. Secrets (e.g. `GEMINI_API_KEY`) live only in `backend/.env`.

## Decisions and dependencies
- **Tailwind CSS 3.4.19, not 4.x.** Tailwind 4 relies on CSS `@property` rules, which browsers ignore inside Shadow DOM, risking a broken widget in Phase 10. Revisit only with evidence.
- Python deps pinned in `backend/requirements.txt` (runtime) and `requirements-dev.txt` (tests: pytest, httpx). Frontend deps pinned exactly in `frontend/package.json`.
- Phase 2 added `pandas` 3.1.2 and `openpyxl` 3.1.5 (both on the agreed stack) and their pinned dependencies (numpy, et_xmlfile, python-dateutil, tzdata). Test tooling is limited to pytest and httpx so far.
- Phase 3 added `torch` 2.15.0+cpu (CPU-only build from `https://download.pytorch.org/whl/cpu`; the PyPI Linux wheel is the multi-GB CUDA build), `sentence-transformers` 6.3.0 and `chromadb` 1.5.9, with all transitive dependencies pinned in `backend/requirements.txt` (verified to resolve in a fresh virtual environment). ChromaDB brings onnxruntime, grpcio, opentelemetry and kubernetes client libraries as hard dependencies; none runs as a separate service.
- Phase 2 design choice: a validated JSON snapshot (`data/faq_snapshot.json`) is the protected last-known-good FAQ copy that Phase 3 will build the index from.

## Data
Everything in `data/` (FAQ.xlsx, the snapshot) and every real `.env` file are git-ignored and must stay out of version control.

## Known limitations / open items
- Network hosts needed: `huggingface.co` + `*.hf.co` (model download), `download.pytorch.org` + `download-r2.pytorch.org` (CPU torch), `ai.google.dev` (Gemini docs, Phases 5-6). All verified reachable on 2026-12-08.
- Tests load the real MiniLM model (about 6 s once per run) and need it cached or downloadable.
- FastAPI serves `/docs` by default; decide in Phase 8 whether to disable it in production.
- Starlette's test client warns it prefers `httpx2`; not adopted (would be a new dependency).
