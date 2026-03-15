# Architecture Decisions (ADR-Style Summary)

This file captures major architecture/tooling decisions, why they were made, alternatives considered, and how each decision supports project goals.

## Project Goals
- Generate grounded, non-invented resume artifacts from source PDFs.
- Keep execution auditable and reproducible.
- Support low-friction local operation while allowing phased scalability.
- Maintain a lightweight, single-language operational stack.

## Decision 1: Use Python/FastAPI for API + UI
- Status: accepted
- Decision:
  - Use FastAPI for both REST/SSE API and server-rendered UI (Jinja2 templates).
- Why:
  - Single-language codebase for faster iteration and lower cognitive load.
  - Lightweight runtime (no Node build/runtime dependency).
  - Strong fit for internal/operator-focused workflows.
- Alternatives considered:
  - Next.js frontend + API proxy
  - Separate frontend SPA
- Tradeoff:
  - Less frontend ecosystem richness than SPA frameworks.
- Supports goals:
  - Simplifies operations and improves maintainability for single-user/early-stage usage.

## Decision 2: Model run orchestration as explicit pipeline graph
- Status: accepted
- Decision:
  - Use LangGraph-driven node pipeline for run lifecycle.
- Why:
  - Clear stage boundaries (requirements, retrieval, planning, generation, verification, compile, persist).
  - Easier deterministic eventing and debugging than opaque procedural flow.
- Alternatives considered:
  - Monolithic function with step flags
  - Generic task queue workflow as first implementation
- Tradeoff:
  - Additional orchestration abstraction.
- Supports goals:
  - Reproducibility, auditability, and safer incremental enhancements.

## Decision 3: Keep retrieval provider-pluggable with feature flags
- Status: accepted
- Decision:
  - Support `keyword` and `semantic` retrieval backends behind config.
- Why:
  - Enables shipping with deterministic baseline retrieval and upgrading relevance without rewrites.
  - Supports experiments and fallback behavior.
- Alternatives considered:
  - Semantic retrieval only from day one
  - Hardcoded keyword retrieval permanently
- Tradeoff:
  - Slight configuration complexity.
- Supports goals:
  - Progressive accuracy improvements while preserving reliability.

## Decision 4: Persist source/chunk data in Postgres with JSON + vector evolution path
- Status: accepted
- Decision:
  - Use Postgres core schema plus pgvector migration for embeddings.
- Why:
  - Stable relational core for run artifacts/events.
  - Native vector support path without replacing persistence layer.
- Alternatives considered:
  - Dedicated vector DB
  - File-only storage
- Tradeoff:
  - Migration complexity and extension/image dependency management.
- Supports goals:
  - Scalability path with minimal platform churn.

## Decision 5: Enforce verifier gate before PDF generation
- Status: accepted
- Decision:
  - No compile/finalization when grounding verifier fails.
- Why:
  - Core product promise is no invention.
  - Safer to degrade to `needs_review` than return potentially fabricated output.
- Alternatives considered:
  - Soft warnings only
  - Compile always and annotate risk
- Tradeoff:
  - Some runs blocked requiring review.
- Supports goals:
  - Preserves trust and factual integrity of generated resumes.

## Decision 6: Add ATS roundtrip check as post-compile quality gate
- Status: accepted
- Decision:
  - Extract text from generated PDF and score against minimum quality thresholds.
- Why:
  - PDF can compile yet still be poor for ATS parsing.
  - Catch structural/render issues early.
- Alternatives considered:
  - Manual QA only
  - No ATS validation
- Tradeoff:
  - Additional processing and threshold tuning effort.
- Supports goals:
  - Improves practical output quality, not just compile success.

## Decision 7: Support hardened TeX compile backend (`local` vs `docker`)
- Status: accepted
- Decision:
  - Configurable compile backend with container isolation/resource limits.
- Why:
  - Safer execution profile and more deterministic compile environment.
  - Keeps local fallback for simplicity.
- Alternatives considered:
  - Local compile only
  - Container compile only
- Tradeoff:
  - More configuration surface.
- Supports goals:
  - Reliability and security posture for production-like usage.

## Decision 8: Introduce optional async queue (`background` vs `rq`)
- Status: accepted
- Decision:
  - Feature-flagged run execution backend:
    - `background` (in-process)
    - `rq` (Redis-backed worker)
- Why:
  - Preserve simple startup mode while enabling scalable async processing.
  - Fail-open fallback supports resilience if queue unavailable.
- Alternatives considered:
  - Queue-only architecture from start
  - No worker queue
- Tradeoff:
  - Operational complexity (Redis + worker) in queue mode.
- Supports goals:
  - Allows scaling and reliability improvements without forcing complexity early.

## Decision 9: Add request/event audit model for observability
- Status: accepted
- Decision:
  - Persist normalized run events and emit SSE stream.
- Why:
  - Needed to debug multi-step pipelines and communicate progress to UI.
- Alternatives considered:
  - Logs-only observability
  - Polling-only status
- Tradeoff:
  - Additional event storage volume.
- Supports goals:
  - Deterministic traceability and better operational visibility.

## Decision 10: Keep storage adapter abstraction
- Status: accepted
- Decision:
  - Use `StorageAdapter` interface with current local implementation.
- Why:
  - Isolates artifact persistence from pipeline logic.
  - Preserves upgrade path (e.g., Drive/S3) with minimal business-logic changes.
- Alternatives considered:
  - Hardcoded filesystem writes
- Tradeoff:
  - Small abstraction overhead.
- Supports goals:
  - Extensibility with low refactor risk.

## Decision 11: Defer auth/desktop-wrapper to post-validation phase
- Status: intentionally deferred
- Decision:
  - Prioritize core pipeline correctness/usability before auth or desktop packaging.
- Why:
  - Single-user current usage and need to validate core value first.
- Alternatives considered:
  - Build auth and wrapper immediately
- Tradeoff:
  - Security/multi-user readiness deferred.
- Supports goals:
  - Maximizes delivery speed for functional validation.

## Decision 12: Prefer explicit migration ownership
- Status: accepted
- Decision:
  - API service runs migrations; worker does not.
- Why:
  - Avoid DDL race conditions on startup.
- Alternatives considered:
  - Every service runs migrations
- Tradeoff:
  - Startup dependency ordering matters.
- Supports goals:
  - Operational stability and predictable boot behavior.

## Interview Talking Points
- “We used feature flags to separate baseline reliability from scalable paths, reducing migration risk.”
- “We designed explicit quality gates: verifier before compile, ATS after compile.”
- “We kept abstractions where replacement risk was high (storage/retrieval/execution backend), and avoided abstraction where unnecessary.”
- “We simplified the stack to Python-only UI + API to reduce operational drag and accelerate iteration.”
