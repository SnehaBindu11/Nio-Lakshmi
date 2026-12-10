# Environment Report — Phase 0

Date: 2026-12-08. Container: Linux 6.18 (cloud session; reclaimed after inactivity, so work must be pushed to GitHub to persist).

## Installed tools
| Tool | Version | Status |
|---|---|---|
| Python | 3.13.18 | OK (see wheel check) |
| pip | 24.0 | OK |
| uv | 0.11.32 | Present (not in agreed stack; venv + pip will be used unless approved) |
| Node.js | v22.23.5 | OK |
| npm | 10.9.9 | OK |
| Git | 2.43.0 | OK |
| Docker | 29.9.3 | Present (daemon/build ability NOT yet verified; checked in Phase 11) |
Resources: 4 CPU, 15 GB RAM, ~60 GB free disk.

## Python 3.13 wheel compatibility (PyPI metadata only, nothing installed)
sentence-transformers 6.3.0, torch 2.15.0 (cp313 wheels), chromadb 1.5.9 (cp39-abi3 manylinux x86_64 wheel), rank-bm25 0.2.2 (pure Python), pandas 3.1.2, openpyxl 3.1.5, fastapi 0.165.2, pydantic-settings 2.16.4, uvicorn 0.56.0, httpx 0.29.0, numpy 2.5.5 all publish Python 3.13-compatible wheels. Actual installation and import success is verified in the phase that installs each package. Exact pinned versions are decided in Phase 1/3.
Candidate Gemini SDK on PyPI: google-genai 3.8.0. NOT selected; to be verified against official docs in Phase 5.

## Network reachability from this container
| Host | Result |
|---|---|
| pypi.org, files.pythonhosted.org | Reachable |
| registry.npmjs.org | Reachable |
| generativelanguage.googleapis.com | Reachable (404 on root path is normal) |
| ai.google.dev (Gemini docs) | BLOCKED by agent proxy |
| huggingface.co (+ API, LFS CDN) | BLOCKED by agent proxy |

## Network re-test after the owner updated the allow-list (2026-12-08, during Phase 2)
huggingface.co: 200 and the MiniLM config.json downloads (200). ai.google.dev: reachable (301 redirect). HF download CDNs (cas-bridge.xethub.hf.co, cdn-lfs-us-1.hf.co) accept the proxy tunnel but return 403 for a bare root URL, which is the origin's normal response, not a proxy block. cdn-lfs.huggingface.co returns 502 (likely retired). The full model download is verified in Phase 3. The two BLOCKERS below are therefore RESOLVED pending that real download.

## BLOCKERS (original Phase 0 finding; see re-test above)
1. **huggingface.co is blocked.** all-MiniLM-L6-v2 weights cannot be downloaded (needed in Phase 3). Fix: allow huggingface.co (and its CDN hosts, e.g. cdn-lfs.huggingface.co / cas-bridge.xethub.hf.co — exact hosts to be confirmed on first download) in the environment network settings, or supply the model files manually. No substitute model will be used.
2. **ai.google.dev is blocked.** Needed to verify Gemini model identifiers and SDK signatures from official documentation (Phases 5 and 6). Fix: allow ai.google.dev (and possibly cloud.google.com / googleapis docs hosts).

## Phase 3 network and install record (2026-12-08)
All reachable once the owner allowed them: huggingface.co, us.aws.cdn.hf.co (model weights), download.pytorch.org (CPU index), download-r2.pytorch.org (the CPU torch wheel file, found only by testing: the index links to it), PyPI. Installed in backend/.venv: torch 2.15.0+cpu (no CUDA/NVIDIA packages; `pip check` clean), sentence-transformers 6.3.0, chromadb 1.5.9. Venv size about 1.5 GB.

## Inputs received
- FAQ Excel: stored at data/FAQ.xlsx (gitignored). Sheet "Sheet1"; headers exactly FAQID, Query, Answer; 80 data rows (FAQ001–FAQ080); no blank cells, no duplicate IDs, no extra columns, no padded whitespace. Ingestion validation will be formally tested in Phase 2.
- Gemini API key: stored in backend/.env (gitignored, mode 600). Not yet tested against the API. The model identifiers have NOT been chosen.

## FAQ content observations
FAQ content details are intentionally not recorded in this public repository. In short: many answers are very brief or refer the reader elsewhere; the bot can return them only as written and cannot add detail or contact information.

## Proposed local commands (to be run in Phase 1, after approval)
    python3 -m venv backend/.venv && source backend/.venv/bin/activate
    pip install -r backend/requirements.txt
    uvicorn app.main:app --reload --port 8000     # from backend/
    cd frontend && npm install && npm run dev

## Directory structure
    nio_lakshmi/
      CLAUDE.md  PROJECT_SPEC.md  IMPLEMENTATION_PLAN.md  README.md  .gitignore
      backend/   (backend/.env is local only)
      frontend/  scripts/  data/FAQ.xlsx (local only)  docs/
