# RoleForge

Production-oriented monorepo with:
- `apps/api`: FastAPI API + FastAPI server-rendered UI + LangGraph pipeline
- SQLite persistence + filesystem artifacts
- Codex Automation-fed job inbox and review workflow
- Docker Compose orchestration

## Quick Start

### 1) Configure environment

```bash
cp .env.example .env
```

By default, RoleForge uses:
- OpenAI for the full tailoring workflow (`gpt-5.4`)

Set `OPENAI_API_KEY` in `.env` to run the default single-model setup.

Automation input is read from:

```text
automation-output/config/job_search.md
automation-output/jobs/<YYYY-MM-DD>/jobs.json
```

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
- SQLite database: `./data/roleforge.db`
- Automation inbox: `./automation-output/jobs/<YYYY-MM-DD>/jobs.json`

### 4) Use the UI

Open `http://localhost:8000/` and use:
- `/ui/jobs` to review automation-discovered jobs and queue tailored packets
- `/ui/sources` to ingest source PDFs by path (inside docker: `/data/sources/<file>.pdf`)
- `/ui/runs/<run_id>` to watch live run events and download artifacts
- `/ui/applications` to manage the application tracker, follow posting/run links, and delete stale postings

### 5) Automation Contract

The job review UI expects the automation to write a normalized daily inbox file:

```json
{
  "jobs": [
    {
      "company": "ExampleCo",
      "role": "Senior Data Engineer",
      "job_description": "Full text job description...",
      "url": "https://example.com/jobs/123",
      "source": "Greenhouse",
      "location": "Remote",
      "posted_date": "2026-03-15",
      "seniority": "Senior",
      "fit_note": "Strong SQL and orchestration match."
    }
  ]
}
```

Required fields per job:
- `company`
- `role` or `title`
- `job_description` or `jd_text`

Recommended fields:
- `url`
- `source`
- `location`
- `posted_date`
- `seniority`
- `fit_note`

## Desktop Packaging Notes

- Docker Desktop is the easiest cross-OS runtime for RoleForge today.
- The Compose stack now reads desktop-friendly settings from `.env`, including port overrides and LLM credentials.
- If you only want a local smoke test without external LLMs, set `DEFAULT_LLM_BACKEND=mock` in `.env`.

## Development

### API

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
cd apps/api
uvicorn app.main:app --reload --port 8000
```

## Notes
- Phase 1 retrieval uses keyword scoring over chunked PDF text.
- Retrieval backends are feature-flagged via `RETRIEVAL_BACKEND`:
  - `keyword` (default, Python)
  - `semantic` (Python embeddings)
- TeX compile backends are feature-flagged via `TEX_COMPILE_BACKEND`:
  - `local` (default)
  - `docker` (containerized compile with CPU/memory/pids/network limits)
- ATS roundtrip checks run after successful PDF compile; failing checks move run status to `needs_review`.
- Verifier gate enforces no-invention constraints and blocks PDF compile on failure.
- The tailoring pipeline uses one LLM config for structured planning and final document drafting.
- Resume and cover letter outputs are rendered separately and merged into one `application_packet.pdf`.
- Job selections from `/ui/jobs` automatically create or update draft application tracker entries.
- The application tracker is stored in SQLite, not a spreadsheet.

## Architecture References
- Decision log for tool/architecture rationale: `docs/ARCHITECTURE_DECISIONS.md`
- Service-by-service architecture map: `docs/SERVICE_ARCHITECTURE_MAP.md`
- Debug/challenge log: `CHALLENGES.md`
- Architecture source of truth for the current simplified workflow: `ARCHITECTURE.md`
