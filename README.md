# Auto Job Apply

Production-oriented monorepo with:
- `apps/api`: FastAPI API + FastAPI server-rendered UI + LangGraph pipeline
- Postgres persistence + Redis worker queue
- Docker Compose orchestration

## Quick Start

### 1) Start stack

```bash
docker compose up --build
```

Services:
- API: `http://localhost:8000`
- FastAPI UI: `http://localhost:8000/`
- API docs: `http://localhost:8000/docs`
- Postgres: `localhost:5432`
- Redis: `localhost:6379`

### 2) Use the UI

Open `http://localhost:8000/` and use:
- `/ui/sources` to ingest source PDFs by path (inside docker: `/data/sources/<file>.pdf`)
- `/ui/tailor` to submit runs
- `/ui/runs/<run_id>` to watch live run events and download artifacts
- `/ui/applications` to manage the application tracker

## Development

### API

```bash
cd apps/api
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

## Notes
- Phase 1 retrieval uses keyword scoring over chunked PDF text.
- Retrieval backends are feature-flagged via `RETRIEVAL_BACKEND`:
  - `keyword` (default, Python)
  - `semantic` (Python embeddings)
- Run execution backends are feature-flagged via `RUN_EXECUTION_BACKEND`:
  - `background` (default, FastAPI `BackgroundTasks`)
  - `rq` (Redis + RQ worker queue)
- TeX compile backends are feature-flagged via `TEX_COMPILE_BACKEND`:
  - `local` (default)
  - `docker` (containerized compile with CPU/memory/pids/network limits)
- ATS roundtrip checks run after successful PDF compile; failing checks move run status to `needs_review`.
- Verifier gate enforces no-invention constraints and blocks PDF compile on failure.
- LLM layer is provider-abstracted and defaults to deterministic mock behavior for local runs.
- Phase 2+ interfaces are stubbed with TODO markers.

## Architecture References
- Decision log for tool/architecture rationale: `docs/ARCHITECTURE_DECISIONS.md`
- Service-by-service architecture map: `docs/SERVICE_ARCHITECTURE_MAP.md`
- Debug/challenge log: `CHALLENGES.md`
