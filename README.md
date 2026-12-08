# Nio Lakshmi — MVP 1.0

Multilingual FAQ chatbot widget, answering only from an authorised Excel FAQ.
Authoritative documents: `PROJECT_SPEC.md`, `IMPLEMENTATION_PLAN.md`, `CLAUDE.md`.

**Current status:** Phase 1 (foundation) implemented. No chatbot logic yet. See the tracker in `IMPLEMENTATION_PLAN.md`.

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

## Configuration
`backend/.env.example` lists every setting named in the spec; only `APP_NAME` and `ENVIRONMENT` are read today.
`frontend/.env.example` holds browser-visible settings only. Secrets (e.g. `GEMINI_API_KEY`) live only in `backend/.env`.

## Decisions and dependencies
- **Tailwind CSS 3.4.19, not 4.x.** Tailwind 4 relies on CSS `@property` rules, which browsers ignore inside Shadow DOM, risking a broken widget in Phase 10. Revisit only with evidence.
- Python deps pinned in `backend/requirements.txt` (runtime) and `requirements-dev.txt` (tests: pytest, httpx). Frontend deps pinned exactly in `frontend/package.json`.
- Test tooling is limited to pytest and httpx so far.

## Data
`data/FAQ.xlsx` (company FAQ) and `backend/.env` are git-ignored and must stay out of version control.

## Known limitations / open items
- Phase 3 needs huggingface.co and Phase 5-6 need ai.google.dev reachable from the dev environment (currently blocked in the cloud sandbox).
- FastAPI serves `/docs` by default; decide in Phase 8 whether to disable it in production.
- Starlette's test client warns it prefers `httpx2`; not adopted (would be a new dependency).
