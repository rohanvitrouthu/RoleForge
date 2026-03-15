# Architecture Roadmap

## 1) Purpose
This document is the architectural source of truth for the project. It explains why each major tool was selected, how data and control flow through the system, and what constraints must remain stable as we scale beyond Phase 1.

Primary goals:
- Tailor a locked base resume (`A` or `B`) to a target JD using a controlled pipeline.
- Enforce strict no-invention grounding from source PDFs.
- Generate deterministic artifacts (`.tex`, optional cover letter, `.pdf`, verifier reports, logs).
- Track applications operationally in Postgres and expose via web UI.
- Keep provider and storage abstraction boundaries stable for future extensions (Drive, worker queues, embedding retrieval).

## 2) Architectural Principles
- Grounded generation first: writing is gated by evidence and verifier checks.
- Deterministic run traceability: each run persists events, model config, artifacts, and outcomes.
- Replaceable infrastructure: LLM providers, storage backends, retrieval methods are interfaces, not hardcoded implementations.
- API-first boundaries: web and future desktop integrate via HTTP contracts.
- Phase-safe extensibility: Phase 1 simple path works now; Phase 2+ capabilities are additive.

## 3) Why This Stack

### FastAPI Server-Rendered UI (Jinja2)
- Lightweight operator-facing UI without Node.js runtime/build steps.
- Same Python runtime for API and UI simplifies deployment and debugging.
- Direct integration with existing HTTP endpoints and SSE streams.

### FastAPI + LangGraph
- FastAPI gives fast, explicit REST + SSE endpoint development.
- LangGraph maps directly to a controlled, auditable state-machine pipeline.
- BackgroundTasks supports Phase 1 async runs without introducing queue complexity too early.

### Postgres
- Reliable relational core for runs/events/artifacts/applications.
- JSONB allows flexible payload storage for plans/evidence/reports.
- Native path to pgvector in Phase 3 without system replacement.

### Local filesystem artifact storage
- Immediate, low-friction artifact persistence for dev and initial production-like testing.
- Predictable folder hierarchy for reproducibility and debugging.
- Storage adapter boundary enables future Google Drive support.

### Multi-LLM split (planner vs writer)
- Planner model (cheap/open/local) handles orchestration-style reasoning and tool planning.
- Writer model (larger) is reserved for final high-quality LaTeX text generation.
- This controls cost and preserves quality where it matters.

## 4) High-Level System View

```mermaid
flowchart LR
  U["User (FastAPI UI)"] --> A["FastAPI API + UI"]
  U -->|SSE subscribe| A

  A --> P["LangGraph Pipeline"]
  P --> DB[("Postgres")]
  P --> FS["Artifact Storage (LocalFileStorage)"]
  P --> LLM1["Planner LLM Provider"]
  P --> LLM2["Writer LLM Provider"]
  P --> TEX["LaTeX Compiler Service"]

  A --> DB
  A --> FS

  DB --> EVT["run_events stream"]
  EVT --> A
```

## 5) Pipeline Flow (Run Lifecycle)

```mermaid
flowchart TD
  S["POST /runs"] --> R0["Create run (pending)"]
  R0 --> R1["extract_requirements_node"]
  R1 --> R2["retrieve_evidence_node"]
  R2 --> R3["map_evidence_node"]
  R3 --> R4["build_diff_plan_node"]
  R4 --> R5["generate_latex_node"]
  R5 --> V["verify_grounding_node"]

  V -->|pass| C["compile_pdf_node"]
  V -->|fail| NR["status = needs_review; skip compile"]

  C --> PERS["persist_artifacts_node"]
  NR --> PERS
  PERS --> E["emit_events_node"]
  E --> DONE["terminal status + SSE terminal event"]
```

## 6) Module Boundaries

### `apps/api/app/api/routes`
- HTTP contracts only.
- Input validation, response shaping, async run kickoff, SSE stream transport.

### `apps/api/app/services/pipeline`
- Core orchestration state machine.
- Emits deterministic `run_events` and controls run status transitions.

### `apps/api/app/services/llm`
- Provider abstraction boundary:
  - `call_planner(messages, tools?) -> structured output`
  - `call_writer(messages) -> latex text`
- Token/cost metadata emitted to events.

### `apps/api/app/services/retrieval`
- Phase 1 keyword retrieval against `document_chunks`.
- Phase 3 semantic retrieval plugs in here with pgvector.

### `apps/api/app/services/verify`
- Rule-based no-invention gate.
- Must block finalization/compile for unsupported claims.

### `apps/api/app/services/storage`
- Artifact write abstraction.
- `LocalFileStorage` now; `GoogleDriveStorage` later with same contract.

### `apps/api/app/ui`
- Operator experience: ingest sources, create runs, observe progress, inspect outputs, maintain applications table.

## 7) Data Architecture
Core entities:
- Source truth: `source_documents`, `document_chunks`.
- Run execution: `runs`, `run_requirements`, `run_evidence`, `run_plan`, `run_events`, `run_artifacts`.
- Ops tracking: `applications`.

Design rationale:
- Normalize execution stages for auditability.
- Keep generated heavy text/artifacts in both DB metadata and filesystem URIs.
- Preserve enough run context to reproduce or debug exact output.

## 8) Grounding and Safety Contract
Non-negotiable constraints:
- No claims outside source PDFs.
- Any changed experience bullet must map to evidence snippets.
- No new employers/titles/dates/skills absent from allowed evidence set.
- Verifier failure => `needs_review`; no PDF compile.
- No file writes outside `ARTIFACTS_ROOT`.

## 9) Artifact Layout Contract

```text
ARTIFACTS_ROOT/
  sources/<name>/<version>/...
  runs/<YYYY>/<MM>/<DD>/<company_slug>__<role_slug>__<run_id>/
    inputs/
      jd.txt
      metadata.json
    outputs/
      resume.tex
      cover_letter.tex (mode-dependent)
      resume.pdf (if verifier passes + compile succeeds)
      verifier_report.json
      evidence_map.json
    logs/
      events.jsonl
      compile.log
```

## 10) Observability Contract
Minimum required in every run:
- Structured run events for each graph node completion/failure.
- Request IDs at API layer.
- Stored model backend/model/token/cost metadata for planner + writer calls.

## 11) Scaling Roadmap (Architecture Evolution)
- Phase 2: stronger verifier heuristics, diff UI, richer audits, artifact download hardening.
- Phase 3: pgvector + semantic retrieval + cache + optional worker queue.
- Phase 4: hardened TeX compilation environment and ATS parseability checks.
- Phase 5: authentication and Drive adapter productionization.

## 12) Decision Log (Current)
- Keep FastAPI BackgroundTasks in Phase 1; defer queue to Phase 3 to reduce early complexity.
- Use local artifact storage first for deterministic local/dev behavior and easy debugging.
- Keep LLM provider pluggable from day 1 to avoid vendor lock-in.
- Keep no-invention checks rule-based first; add model-assisted verification as optional later, never replacing hard rules.
