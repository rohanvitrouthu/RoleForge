# Delivery Tracker

## Phase 0: Foundations

- [x] Monorepo scaffold (`apps/api`)
  - Acceptance: folders and app entrypoints exist and boot.
  - Tests: `docker compose up --build` starts all services.
- [x] Docker Compose (`api`, `postgres`, `redis`, `worker`)
  - Acceptance: services networked, env configured, health checks pass.
  - Tests: `GET /health` from API and FastAPI UI loads.
- [x] Lint/format/typecheck in CI (baseline scripts)
  - Acceptance: scripts exposed in each app (`lint`, `typecheck`, `test`).
  - Tests: run scripts locally (CI workflow TODO in Phase 2).
- [x] `/health` endpoints
  - Acceptance: API `/health` and web `/` reachable.
  - Tests: curl endpoints.

## Phase 1: MVP Tailoring

- [x] Source ingestion + chunking to DB
  - Acceptance: `/sources/ingest` writes `source_documents` + `document_chunks`.
  - Tests: integration test with fixture PDF/text extraction path.
- [x] Retrieval v1 keyword/BM25-style scoring
  - Acceptance: top-k relevant chunks returned by requirement terms.
  - Tests: unit test scoring deterministic ranking.
- [x] LangGraph pipeline v1
  - Acceptance: requirements -> evidence -> plan -> write -> verify -> persist.
  - Tests: integration test run reaches `completed` or `needs_review` deterministically.
- [x] `/runs` endpoints + SSE events
  - Acceptance: create run, fetch run, stream events in order.
  - Tests: API tests for POST/GET and event stream payload shape.
- [x] FastAPI UI `/ui/tailor` with live progress + LaTeX output
  - Acceptance: form submit triggers run and displays SSE progress and final LaTeX.
  - Tests: manual browser test.
- [x] Applications table CRUD (basic)
  - Acceptance: filter/list/create/update application records from UI.
  - Tests: API route tests and manual UI test.

## Phase 2: Robustness + Observability

- [x] Verifier improvements + stricter grounding
  - Acceptance: expanded entity/date consistency checks and confidence thresholds.
  - Tests: adversarial verifier unit suite.
- [x] Diff view (base vs tailored)
  - Acceptance: inline textual diff for changed bullets and sections.
  - Tests: snapshot tests in web.
- [x] Better run audit (events, logs)
  - Acceptance: normalized event taxonomy + correlation IDs exposed in UI.
  - Tests: integration test asserts event schema.
- [x] Artifact downloads
  - Acceptance: signed/local links for `.tex`, `.pdf`, reports.
  - Tests: route tests for downloads.

## Phase 3: Embeddings + pgvector + scalability

- [x] pgvector integration
  - Acceptance: extension enabled and vectors persisted for chunks.
  - Tests: migration + retrieval tests.
- [x] Semantic retrieval
  - Acceptance: embedding similarity retrieval behind feature flag.
  - Tests: relevance regression test set.
- [x] Caching
  - Acceptance: repeated JD/base pair avoids duplicate generation.
  - Tests: cache hit/miss integration tests.
- [x] Optional worker queue (Redis + RQ/Celery)
  - Acceptance: asynchronous worker executes runs reliably.
  - Tests: queue integration tests.

## Phase 4: PDF compile hardening + future desktop

- [x] Containerized TeX pipeline hardening
  - Acceptance: deterministic compilation image + resource limits.
  - Tests: compile fixture with failure and success logs.
- [x] ATS extraction check
  - Acceptance: generated PDF roundtrip text quality check.
  - Tests: parser-based score threshold tests.
- [x] Prep for desktop wrapper (deferred by choice for now)
  - Acceptance: all capabilities available via HTTP-only contracts.
  - Tests: contract tests.

## Phase 5: Auth + Drive connector (later)

- [x] Add auth (deferred by choice for now)
  - Acceptance: authenticated endpoints and role separation.
  - Tests: auth integration tests.
- [x] Google Drive storage adapter (deferred by choice for now)
  - Acceptance: artifact writes via adapter with same interface as local.
  - Tests: adapter unit tests with mocked Drive API.
