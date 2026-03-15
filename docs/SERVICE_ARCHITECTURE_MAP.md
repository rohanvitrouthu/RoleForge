# Service Architecture Map

This file maps concrete services/modules to architecture decisions and explains how each supports end-to-end project goals.

## End-to-End Flow
1. UI/API receives run request.
2. Pipeline extracts requirements and retrieves evidence.
3. Diff plan + LaTeX generation happen under grounding constraints.
4. Verifier gate decides pass or `needs_review`.
5. Compile and ATS checks run when eligible.
6. Artifacts/events persist and status is finalized.

## Core Modules and Rationale

## 1) UI Layer
- Module(s):
  - `apps/api/app/ui/routes.py`
  - `apps/api/app/templates/*`
- Responsibility:
  - Operator interface for source ingest, run submission, run tracking, artifact download, applications management.
- Why this tool:
  - FastAPI + Jinja2 keeps UI and API in one Python service.
- Architectural support:
  - Lightweight daily operations without external frontend runtime.

## 2) API Contract Layer
- Module(s):
  - `apps/api/app/api/routes/runs.py`
  - `apps/api/app/api/routes/sources.py`
  - `apps/api/app/api/routes/applications.py`
  - `apps/api/app/api/routes/health.py`
- Responsibility:
  - Input validation, endpoint orchestration, status/event exposure, artifact download routing.
- Why this tool:
  - FastAPI gives typed request/response models and simple dependency injection.
- Architectural support:
  - Stable boundary between UI/clients and backend services.

## 3) Pipeline Orchestration
- Module(s):
  - `apps/api/app/services/pipeline/runner.py`
  - `apps/api/app/services/pipeline/state.py`
- Responsibility:
  - Controlled run lifecycle and node sequencing.
- Why this tool:
  - Graph-style orchestration provides explicit stage transitions.
- Architectural support:
  - Determinism, observability, and easier failure isolation.

## 4) Retrieval
- Module(s):
  - `apps/api/app/services/retrieval/keyword.py`
  - `apps/api/app/services/retrieval/semantic.py`
  - `apps/api/app/services/retrieval/embeddings.py`
- Responsibility:
  - Evidence retrieval using keyword or semantic similarity.
- Why this tool:
  - Feature-flagged backends support controlled evolution of relevance quality.
- Architectural support:
  - Upgrade path from baseline retrieval to vector-assisted retrieval.

## 5) LLM Provider Abstraction
- Module(s):
  - `apps/api/app/services/llm/provider.py`
  - `apps/api/app/services/llm/types.py`
- Responsibility:
  - Planner/writer model calls through a provider interface.
- Why this tool:
  - Avoids hard lock to one model vendor.
- Architectural support:
  - Swap/upgrade providers without changing pipeline business logic.

## 6) Grounding Verification
- Module(s):
  - `apps/api/app/services/verify/verifier.py`
- Responsibility:
  - Rule-based no-invention checks and gating decision.
- Why this tool:
  - Deterministic rules are auditable and explainable.
- Architectural support:
  - Core trust guarantee for generated output.

## 7) ATS Quality Verification
- Module(s):
  - `apps/api/app/services/verify/ats.py`
- Responsibility:
  - Post-compile PDF text extraction and minimum quality scoring.
- Why this tool:
  - Ensures output is parseable/useful for ATS workflows, not only syntactically valid PDF.
- Architectural support:
  - Practical output quality gate aligned with real-world usage.

## 8) Compile Service
- Module(s):
  - `apps/api/app/services/compiler/latex.py`
- Responsibility:
  - Compile LaTeX into PDF with `local` or containerized backend.
- Why this tool:
  - Backend switch supports simplicity in dev and isolation in hardened mode.
- Architectural support:
  - Safer and more deterministic artifact generation.

## 9) Artifact Storage Adapter
- Module(s):
  - `apps/api/app/services/storage/base.py`
  - `apps/api/app/services/storage/local.py`
  - `apps/api/app/services/storage/factory.py`
  - `apps/api/app/services/storage/path_resolver.py`
- Responsibility:
  - Persist/retrieve artifacts and guard path safety.
- Why this tool:
  - Adapter interface isolates persistence concerns from pipeline logic.
- Architectural support:
  - Replaceable storage backend while preserving existing contracts.

## 10) Queue Execution Adapter
- Module(s):
  - `apps/api/app/services/queue/rq_queue.py`
  - `apps/api/app/workers/rq_worker.py`
- Responsibility:
  - Async run dispatch and worker execution for scalable processing.
- Why this tool:
  - Redis + RQ is simple to operate and aligns with Python stack.
- Architectural support:
  - Asynchronous scalability without forcing queue-only operation.

## 11) Observability/Audit Events
- Module(s):
  - `apps/api/app/services/audit/events.py`
  - `apps/api/app/api/routes/runs.py` (SSE)
- Responsibility:
  - Event normalization, ordered run event persistence, live stream to UI.
- Why this tool:
  - Structured event model improves debugging and progress transparency.
- Architectural support:
  - Traceability and operational confidence.

## 12) Persistence Model
- Module(s):
  - `apps/api/app/models/models.py`
  - `apps/api/alembic/versions/*`
- Responsibility:
  - Durable schema for source docs, chunks, runs, evidence, plans, artifacts, events, applications.
- Why this tool:
  - Postgres relational model plus JSON/vector support for mixed structured/unstructured data.
- Architectural support:
  - Auditable history and scalable retrieval evolution.

## Runtime Services (Docker Compose)
- Service: `db` (`pgvector/pgvector:pg16`)
  - Supports core relational persistence and vector extension.
- Service: `redis`
  - Supports queued run execution.
- Service: `api`
  - Runs migrations and serves API/UI.
- Service: `worker`
  - Executes queued run jobs.

## Feature Flags and Architectural Intent
- Retrieval:
  - `RETRIEVAL_BACKEND=keyword|semantic`
- Execution:
  - `RUN_EXECUTION_BACKEND=background|rq`
- Compile:
  - `TEX_COMPILE_BACKEND=local|docker`

These flags intentionally decouple baseline functionality from scalable/hardened paths so operations can roll forward or back quickly.

## Interview Deep Dive Script (Short)
- “We split responsibilities by service boundary and kept each boundary replaceable.”
- “The pipeline is explicit and evented, which made debugging and audits practical.”
- “We added hard quality gates (grounding + ATS) to align output with business trust requirements.”
- “We used feature flags to introduce complexity only where needed, preserving a reliable baseline mode.”
