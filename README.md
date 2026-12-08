# Nio Lakshmi — MVP 1.0

Multilingual FAQ chatbot widget, answering only from an authorised Excel FAQ.
Authoritative documents: `PROJECT_SPEC.md`, `IMPLEMENTATION_PLAN.md`, `CLAUDE.md`.

**Current status:** Phases 1-2 implemented (foundation, FAQ Excel ingestion). No chatbot logic yet. See the tracker in `IMPLEMENTATION_PLAN.md`.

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
4. From Phase 3, the same command will also rebuild the retrieval index, and the backend must be restarted afterwards.

Behaviour: every invalid row fails the whole ingestion, and all problems are listed with Excel row numbers (empty FAQID/Query/Answer, duplicate FAQIDs, unsupported cell types, missing or duplicated columns, unreadable or non-.xlsx files). A failed run **never modifies** the previous snapshot. The snapshot is written atomically (temp file then replace). Query and Answer text is stored exactly as in the Excel file (not trimmed or rewritten); only FAQID is stripped of surrounding spaces. Blank rows are skipped and reported. Exit code is 0 on success, 1 on failure. The report prints counts, row numbers and FAQIDs only, never FAQ text.
Limits: `.xls` and CSV are not supported; formulas without a saved value are read as empty; only the first sheet is read; duplicate FAQIDs are matched exactly (case-sensitive).

## Configuration
`backend/.env.example` lists every setting named in the spec; `APP_NAME`, `ENVIRONMENT`, `FAQ_FILE_PATH` and `FAQ_SNAPSHOT_PATH` are read today. `FAQ_SNAPSHOT_PATH` is an addition not named in the spec (see the Phase 2 report).
`frontend/.env.example` holds browser-visible settings only. Secrets (e.g. `GEMINI_API_KEY`) live only in `backend/.env`.

## Decisions and dependencies
- **Tailwind CSS 3.4.19, not 4.x.** Tailwind 4 relies on CSS `@property` rules, which browsers ignore inside Shadow DOM, risking a broken widget in Phase 10. Revisit only with evidence.
- Python deps pinned in `backend/requirements.txt` (runtime) and `requirements-dev.txt` (tests: pytest, httpx). Frontend deps pinned exactly in `frontend/package.json`.
- Phase 2 added `pandas` 3.1.2 and `openpyxl` 3.1.5 (both on the agreed stack) and their pinned dependencies (numpy, et_xmlfile, python-dateutil, tzdata). Test tooling is limited to pytest and httpx so far.
- Phase 2 design choice: a validated JSON snapshot (`data/faq_snapshot.json`) is the protected last-known-good FAQ copy that Phase 3 will build the index from.

## Data
Everything in `data/` (FAQ.xlsx, the snapshot) and every real `.env` file are git-ignored and must stay out of version control.

## Known limitations / open items
- Phase 3 needs huggingface.co and Phase 5-6 need ai.google.dev reachable from the dev environment (currently blocked in the cloud sandbox).
- FastAPI serves `/docs` by default; decide in Phase 8 whether to disable it in production.
- Starlette's test client warns it prefers `httpx2`; not adopted (would be a new dependency).
