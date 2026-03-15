# Architecture Roadmap

## 1) Purpose
This document is the architectural source of truth for the current RoleForge workflow.
The system is now optimized for a single-user, automation-assisted application process:

- Codex Automation discovers jobs on a schedule.
- RoleForge presents those jobs in a review inbox.
- The user chooses the base resume and whether a cover letter is needed.
- A single LLM workflow tailors grounded documents and produces a combined application packet PDF.
- SQLite stores operational records and the filesystem stores generated artifacts and automation inputs.

## 2) Core Principles
- Grounded generation first: tailored content must stay anchored to ingested source PDFs.
- Human review stays explicit: automation can discover and rank jobs, but the user chooses which jobs to pursue.
- Simple infrastructure wins: SQLite, filesystem storage, one app service, one LLM path.
- Deterministic traceability: runs, events, artifacts, and application records remain inspectable after generation.
- Low-friction local operation: the project should run on one machine without Redis, Postgres, or multi-provider orchestration.

## 3) Current Stack

### FastAPI Server-Rendered UI (Jinja2)
- Keeps the operator workflow simple and inspectable.
- Avoids frontend build complexity for a tool that is primarily review and operations oriented.
- Supports the new `/ui/jobs` inbox, run detail pages, and application tracker in the same runtime.

### FastAPI + LangGraph
- FastAPI handles HTTP routes, templated UI, and background task kickoff.
- LangGraph still provides a clear state-machine pipeline for requirements extraction, evidence mapping, drafting, verification, rendering, and persistence.

### SQLite
- SQLite is now the default system of record for runs, events, artifacts metadata, source indexes, and applications.
- This keeps local setup lightweight while preserving relational structure and auditability.

### Filesystem Storage
- Source documents, automation inbox inputs, rendered outputs, logs, and packet PDFs live on disk.
- The filesystem remains the contract boundary for automation output (`automation-output/`) and final artifacts (`artifacts/`).

### Single LLM Workflow
- One LLM configuration now drives both structured planning steps and final document drafting.
- The app defaults to OpenAI with `gpt-5.4`, while `mock` remains available for smoke tests and offline verification.

## 4) High-Level System View

```mermaid
flowchart LR
  AUTO["Codex Automation"] --> INBOX["automation-output/jobs/<date>/jobs.json"]
  USER["User"] --> UI["FastAPI UI (/ui/jobs, /ui/runs, /ui/applications)"]
  UI --> DB[("SQLite")]
  UI --> FS["Filesystem"]

  UI --> PIPE["LangGraph Pipeline"]
  PIPE --> LLM["Single LLM Client"]
  PIPE --> DB
  PIPE --> FS

  DB --> EVT["run_events"]
  EVT --> UI
```

## 5) Primary User Workflow

### Daily intake
1. A Codex Automation reads `automation-output/config/job_search.md`.
2. It searches approved job sources.
3. It writes normalized daily output to:
   - `automation-output/jobs/<YYYY-MM-DD>/jobs.json`
   - `automation-output/jobs/<YYYY-MM-DD>/summary.md`

### Review and selection
1. The user opens `/ui/jobs`.
2. RoleForge loads the latest available daily inbox.
3. For each job, the user chooses:
   - base resume `A` or `B`
   - cover letter yes or no
4. Submitting selections creates tailoring runs and upserts draft application records.

### Generation
1. The pipeline extracts requirements from the JD.
2. It retrieves supporting evidence from the source resume and portfolio PDFs.
3. It builds a grounded diff plan.
4. It drafts the tailored resume and optional cover letter using the active writer prompts.
5. It validates structure, verifies grounding, renders PDFs, and merges a final packet PDF.

### Tracking
1. RoleForge writes or updates a draft application record tied to the job and run.
2. The tracker UI exposes posting links, run links, status updates, and deletion for stale postings.

## 6) Pipeline Flow

```mermaid
flowchart TD
  S["POST /runs"] --> R0["Create run (pending)"]
  R0 --> R1["extract_requirements_node"]
  R1 --> R2["retrieve_evidence_node"]
  R2 --> R3["map_evidence_node"]
  R3 --> R4["build_diff_plan_node"]
  R4 --> R5["generate_markdown_node"]
  R5 --> V["verify_grounding_node"]
  V --> M["validate_markdown_node"]

  M -->|pass| C["compile_pdf_node"]
  M -->|needs review| SKIP["skip compile"]

  C --> A["ats_check_node"]
  SKIP --> P["persist_artifacts_node"]
  A --> P
  P --> E["emit_events_node"]
  E --> DONE["terminal status"]
```

## 7) Module Boundaries

### `apps/api/app/ui`
- Operator-facing pages:
  - `/ui/jobs` for review and generation
  - `/ui/runs/<id>` for live traceability
  - `/ui/applications` for tracking and deletion
  - `/ui/sources` for source ingestion

### `apps/api/app/api/routes`
- Programmatic API boundaries for runs, applications, health, and sources.

### `apps/api/app/services/jobs`
- Parses automation output from the filesystem into normalized inbox entries.
- Acts as the contract boundary between Codex Automation and the review UI.

### `apps/api/app/services/pipeline`
- Orchestrates the end-to-end tailoring pipeline.
- Emits run events and persists run-stage data.

### `apps/api/app/services/llm`
- Provides one configured LLM client for both structured JSON generation and text drafting.
- Keeps prompt versioning explicit even though the provider path is now simplified.

### `apps/api/app/services/compiler`
- Renders Markdown to PDF.
- Merges resume and cover letter PDFs into one `application_packet.pdf`.

### `apps/api/app/services/verify`
- Enforces no-invention and ATS-oriented checks before finalization.

## 8) Data Architecture

### SQLite tables
- `source_documents`
- `document_chunks`
- `runs`
- `run_requirements`
- `run_evidence`
- `run_plan`
- `run_artifacts`
- `run_events`
- `applications`

### `applications` model
Each application record stores:
- `date_applied`
- `company`
- `role`
- `status`
- `base_resume_used`
- `run_id`
- `notes`
- `links` JSON for metadata such as `job_url`, source, inbox date, and posted date
- timestamps

### Filesystem contracts
- `automation-output/config/job_search.md`
- `automation-output/jobs/<YYYY-MM-DD>/jobs.json`
- `automation-output/jobs/<YYYY-MM-DD>/summary.md`
- `artifacts/runs/...` for generated outputs and logs

## 9) Artifact Layout Contract

```text
ARTIFACTS_ROOT/
  sources/<name>/<version>/...
  runs/<YYYY>/<MM>/<DD>/<company_slug>__<role_slug>__<run_id>/
    inputs/
      jd.txt
      metadata.json
    outputs/
      resume.md
      cover_letter.md (mode-dependent)
      resume.pdf
      cover_letter.pdf (mode-dependent)
      application_packet.pdf
      verifier_report.json
      evidence_map.json
      diff_report.json
      ats_report.json
      llm_effective_config.json
    logs/
      events.jsonl
      compile.log
```

## 10) Prompting Contract
- Resume and cover letter prompts are versioned files in `apps/api/app/prompts/templates/`.
- The active prompts are Markdown-first because the current renderer compiles Markdown outputs into PDFs.
- Tone rules intentionally avoid generic AI-cliche phrasing and emphasize grounded, role-specific language.

## 11) Operational Notes
- Default config resolves paths from the repo root so the app behaves consistently whether launched from the root or `apps/api`.
- The automation inbox can be empty; `/ui/jobs` treats that as a valid state and shows an instructional empty-state.
- Deleting an application tracker row is now supported for closed or removed postings.

## 12) Near-Term Roadmap
- Add stronger deduplication and enrichment for application tracker entries.
- Add a status like `closed` or `removed` if preserving stale posting history becomes preferable to deletion.
- Improve retrieval quality if keyword matching becomes a bottleneck.
- Evaluate whether the Markdown renderer should evolve toward richer typography or a controlled LaTeX backend again.
