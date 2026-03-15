# Challenges Faced and How They Were Resolved

This document summarizes real implementation/debugging challenges encountered while building the project and how each was resolved.

## Phase 3: Embeddings + pgvector + scalability

### 1) Cache semantics and idempotent run creation
- Symptom: repeated `POST /runs` always created new runs even for identical JD/base combinations.
- Root cause: no dedupe/cache lookup existed at run creation time.
- Resolution:
  - Added cache lookup for matching `base_resume + mode + jd_text` in active/terminal reusable states.
  - Added `cached` flag to create-run response.
  - Emitted `run.cache_hit` event for traceability.
- Outcome: duplicate generation avoided for repeated requests; tests added for cache hit/miss.

### 2) Queue backend integration complexity
- Symptom: needed asynchronous execution beyond in-process `BackgroundTasks`.
- Root cause: app initially had only local background execution path.
- Resolution:
  - Added feature-flagged execution backend: `RUN_EXECUTION_BACKEND=background|rq`.
  - Integrated Redis + RQ enqueue path with fail-open fallback.
  - Added worker entrypoint and compose services for redis/worker.
- Outcome: optional scalable queue execution with controlled rollback to background mode.

### 3) `pydantic-settings` env parsing for list fields
- Symptom: API/worker crashed at startup with:
  - `SettingsError: error parsing value for field "api_cors_origins"`.
- Root cause: `api_cors_origins: list[str]` was supplied as plain string in env; default parser expected JSON for complex types.
- Resolution:
  - Annotated field with `NoDecode`.
  - Added custom validator to accept JSON list, comma-separated string, or single origin string.
- Outcome: robust config parsing across local/dev/docker env styles.

### 4) RQ import mismatch by library version
- Symptom: worker crashed with:
  - `ImportError: cannot import name 'Connection' from 'rq'`.
- Root cause: installed RQ version did not expose `Connection` from top-level import.
- Resolution:
  - Switched worker implementation to `Worker([...], connection=redis_conn)` without `Connection` context import.
- Outcome: worker starts consistently with pinned dependency set.

### 5) Migration race condition (api + worker both running Alembic)
- Symptom: startup failures with duplicate enum creation:
  - `type "run_mode" already exists`.
- Root cause: both `api` and `worker` startup commands executed `alembic upgrade head` concurrently.
- Resolution:
  - Kept migrations only in `api` startup.
  - Removed migration execution from `worker` startup command.
- Outcome: single migration authority, no DDL races on boot.

### 6) Alembic enum creation behavior in initial migration
- Symptom: even with migration sequencing fixes, enum creation still collided in initial schema path.
- Root cause: enum types were created explicitly and then re-triggered by SQLAlchemy enum table DDL path.
- Resolution:
  - Updated initial migration enum column types to `postgresql.ENUM(..., create_type=False)`.
- Outcome: stable first migration execution on clean databases.

## Phase 4: PDF compile hardening + ATS checks

### 7) pgvector extension unavailable on base Postgres image
- Symptom:
  - `extension "vector" is not available`
  - migration `20260307_0002` failed on `CREATE EXTENSION vector`.
- Root cause: DB container used `postgres:16` image without pgvector extension files.
- Resolution:
  - Switched DB image to `pgvector/pgvector:pg16`.
- Outcome: extension creation succeeded in migration path.

### 8) Invalid cast from JSONB to vector during migration backfill
- Symptom:
  - `cannot cast type jsonb to vector`
  - failed on `embedding::vector`.
- Root cause: pgvector does not support direct cast from `jsonb` array.
- Resolution:
  - Converted JSONB arrays to vector literal text (`'[x,y,...]'`) before cast:
    - `('[' || array_to_string(ARRAY(SELECT jsonb_array_elements_text(...)), ',') || ']')::vector`.
- Outcome: migration backfill succeeded for existing embeddings.

### 9) TeX compile hardening design challenge
- Symptom: compile pipeline initially depended on local unrestricted `pdflatex` invocation.
- Root cause: no backend/resource isolation controls.
- Resolution:
  - Added compile backend flag: `TEX_COMPILE_BACKEND=local|docker`.
  - Added hardened flags and docker isolation controls (network none, CPU/memory/pids limits).
- Outcome: deterministic and safer compile path options for local and containerized execution.

### 10) ATS quality regression risk after PDF generation
- Symptom: no post-compile check to validate extractability/ATS-friendly output quality.
- Root cause: pipeline ended at compile/persist without parseability gate.
- Resolution:
  - Added ATS check node after compile.
  - Implemented PDF roundtrip extraction + minimum thresholds:
    - extracted chars/words
    - keyword coverage against generated LaTeX tokens
  - On ATS failure, run status moves to `needs_review`.
- Outcome: generated PDFs now have automated ATS quality gating.

## Frontend Architecture Pivot

### 11) Next.js to FastAPI UI migration
- Context: for daily use, command-line/curl flow was not acceptable; user wanted lighter stack and no Next.js.
- Challenges:
  - Removing Node-based frontend without losing operational workflows.
  - Preserving existing run/event/artifact capabilities.
- Resolution:
  - Added server-rendered FastAPI UI (`Jinja2` templates + static CSS).
  - Implemented pages for:
    - source ingestion
    - run submission
    - live run events
    - artifact download
    - applications tracker
    - runtime settings view
  - Removed `apps/web` and compose web service.
- Outcome: fully Python-based, lightweight operational UI.

## Testing and Verification Notes

### 12) Persistent known test issue
- Symptom: one verifier unit test consistently fails:
  - `tests/test_verifier.py::test_verifier_warning_only_case_still_passes`
- Status: pre-existing before recent infrastructure/UI changes; not introduced by queue/pgvector/UI work.
- Practical handling:
  - continued targeted tests for changed areas
  - flagged as known residual failure during each validation cycle

## Interview Framing (What this demonstrates)

- Ability to debug across layers: app code, migrations, dependency versions, and container runtime.
- Strong bias for safe rollouts:
  - feature flags for backend switching
  - fail-open paths where appropriate
  - targeted integration tests for new behaviors
- Pragmatic architecture evolution:
  - moved from ad-hoc/local paths to queue + migration-safe + resource-controlled execution
  - simplified frontend stack to match team constraints and maintenance goals.
