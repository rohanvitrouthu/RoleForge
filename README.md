# RoleForge

Production-oriented monorepo with:
- `apps/api`: FastAPI API + FastAPI server-rendered UI + LangGraph pipeline
- Postgres persistence + Redis worker queue
- Docker Compose orchestration

## Quick Start

### 1) Configure environment

```bash
cp .env.example .env
```

By default, RoleForge uses:
- Ollama for the planner (`qwen2.5:7b-instruct`)
- Anthropic for the writer (`claude-3-5-sonnet-latest`)

Set `ANTHROPIC_API_KEY` in `.env`, and make sure Ollama is reachable at `OLLAMA_BASE_URL` if you want to use the default multi-agent setup.

### 2) Start the desktop stack

Cross-platform launcher:

```bash
python scripts/launch_roleforge.py
```

Convenience wrappers:
- macOS Finder / Terminal: `scripts/run-roleforge.command`
- Linux shell: `scripts/run-roleforge.sh`
- Windows Command Prompt / PowerShell: `scripts\\run-roleforge.bat`

The launcher will:
- create `.env` from `.env.example` if needed
- start Docker Compose
- wait for `http://localhost:8000/health`
- open the RoleForge UI in your browser

### 3) Manual Docker Compose start

```bash
docker compose up --build
```

Services:
- API: `http://localhost:8000`
- FastAPI UI: `http://localhost:8000/`
- API docs: `http://localhost:8000/docs`
- Postgres: `localhost:5432`
- Redis: `localhost:6379`

### 4) Use the UI

Open `http://localhost:8000/` and use:
- `/ui/sources` to ingest source PDFs by path (inside docker: `/data/sources/<file>.pdf`)
- `/ui/tailor` to submit runs
- `/ui/runs/<run_id>` to watch live run events and download artifacts
- `/ui/applications` to manage the application tracker

## Desktop Packaging Notes

- Docker Desktop is the easiest cross-OS runtime for RoleForge today.
- The Compose stack now reads desktop-friendly settings from `.env`, including port overrides and LLM credentials.
- Docker containers use `DOCKER_OLLAMA_BASE_URL`, which defaults to `http://host.docker.internal:11434` so the planner can reach Ollama running on the host machine.
- If you only want a local smoke test without external LLMs, set `DEFAULT_PLANNER_BACKEND=mock` and `DEFAULT_WRITER_BACKEND=mock` in `.env`.

## Development

### API

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
cd apps/api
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
- LLM layer is provider-abstracted with explicit planner/writer backends and model selection.
- Phase 2+ interfaces are stubbed with TODO markers.

## Architecture References
- Decision log for tool/architecture rationale: `docs/ARCHITECTURE_DECISIONS.md`
- Service-by-service architecture map: `docs/SERVICE_ARCHITECTURE_MAP.md`
- Debug/challenge log: `CHALLENGES.md`
