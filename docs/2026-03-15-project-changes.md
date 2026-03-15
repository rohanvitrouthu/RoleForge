# 2026-03-15 Project Changes

## Scope
This document records the changes made to RoleForge on 2026-03-15, the decisions taken during the refactor, and the reasoning behind those decisions.

## Summary of Changes

### 1) Persistence and runtime simplification
- Switched the default database from Postgres to SQLite.
- Removed Redis/RQ worker usage from the active runtime flow.
- Simplified Docker Compose to a single API service with filesystem-backed state.
- Updated defaults so repo-root paths resolve consistently for:
  - SQLite database
  - artifacts directory
  - automation inbox directory

### 2) LLM workflow simplification
- Replaced the planner/writer multi-provider split with a single LLM configuration.
- Set the app to default to OpenAI with `gpt-5.4`.
- Kept a `mock` backend for tests and local smoke checks.

### 3) Artifact generation changes
- Preserved the Markdown-first generation path.
- Added PDF merging so each run can produce one `application_packet.pdf`.

### 4) New automation-fed review workflow
- Added `automation-output/` as the contract between Codex Automations and RoleForge.
- Added `automation-output/config/job_search.md` as the repo-side search preferences file.
- Added a jobs inbox parser and `/ui/jobs` review UI.
- Redirected the legacy `/ui/tailor` entry point to `/ui/jobs`.
- Added batch submission from the jobs inbox into the run pipeline.

### 5) Application tracking integration
- Connected `/ui/jobs` submission to the application tracker.
- Jobs selected from the inbox now create or update draft application records.
- Added posting/run links in the application tracker UI.
- Added delete support for application records so closed or removed postings can be cleared.

### 6) Prompting updates
- Integrated the user-provided resume and cover-letter guidance into new active prompt versions.
- Adapted the prompt to the current Markdown-first architecture instead of switching the app back to raw LaTeX generation.
- Added stronger tone controls, anti-cliche wording rules, role emphasis guidance, and grounded impact constraints.

### 7) Documentation and verification
- Updated `README.md` to reflect the new inbox-driven workflow and automation contract.
- Rewrote `ARCHITECTURE.md` so it matches the current simplified system instead of the old Postgres/worker/multi-provider design.
- Added and updated tests for:
  - SQLite/default runtime behavior
  - PDF packet merging
  - automation inbox loading
  - job review UI behavior
  - application tracker integration and deletion

## Decisions Taken

### Decision 1: Prefer SQLite + filesystem over Postgres + Redis
Reasoning:
- The project is currently single-user and local-first.
- Postgres and Redis added setup overhead without delivering enough day-to-day value for the target workflow.
- SQLite preserves structured relational tracking while dramatically reducing operational friction.

### Decision 2: Keep LangGraph, but simplify everything around it
Reasoning:
- The pipeline still benefits from explicit staged execution and event logging.
- The complexity problem was not the state machine itself; it was the surrounding infrastructure and provider sprawl.
- Keeping LangGraph avoided a larger rewrite while still letting the system become easier to understand.

### Decision 3: Collapse to one LLM configuration
Reasoning:
- The previous planner/writer split made the system harder to configure and explain.
- The user’s actual goal is a dependable job-to-application workflow, not multi-model experimentation.
- A single LLM path keeps settings, traces, and debugging much simpler.

### Decision 4: Keep Markdown-first output instead of switching back to LaTeX
Reasoning:
- The existing application already had a working Markdown-to-PDF pipeline.
- The user-provided prompt contained valuable writing rules, but its LaTeX requirement conflicted with the current renderer.
- Adapting the prompt preserved the writing quality goals without reopening the renderer architecture.

### Decision 5: Treat Codex Automation as job discovery, not final approval
Reasoning:
- Daily discovery is repetitive and benefits from automation.
- Resume choice and cover-letter choice are still intentional user decisions.
- A review inbox keeps the human in control without forcing manual job search every day.

### Decision 6: Create/update draft application records at submission time
Reasoning:
- Once the user selects a job and starts a run, it is operationally useful to track that work immediately.
- Draft creation at submission time reduces tracker drift.
- Linking the run and posting URL makes the tracker more actionable.

### Decision 7: Support deletion for stale postings
Reasoning:
- Some postings disappear or close before the user finishes the process.
- Deletion is the simplest cleanup path for now.
- A future `closed` or `removed` status can be added later if preserving that history becomes more valuable.

### Decision 8: Make the automation/file contract explicit in the repo
Reasoning:
- The app and automation must agree on a stable file format.
- A documented contract reduces ambiguity when debugging or refining the automation prompt.
- Keeping the contract in version control makes the workflow easier to evolve safely.

## Reasoning Highlights

### Why the project became more interpretable
- Fewer moving parts: one DB, one service, one LLM path.
- Clearer boundaries: automation finds jobs, RoleForge handles review and generation.
- Better traceability: the same SQLite DB tracks runs and applications, while the filesystem stores source inputs and outputs.

### Why the review UI became the default flow
- It matches the actual desired workflow better than a freeform JD paste form.
- It creates a clearer connection between job discovery, document generation, and application tracking.
- It reflects how the user intends to operate the tool daily.

### Why prompt refinement mattered
- The earlier prompts were functional but too generic.
- The user’s prompt introduced stronger editorial guidance, especially for tone and ATS-safe phrasing.
- Integrating that guidance into the active prompt versions raised output quality without needing a separate prompt injection step outside the app.

## Verification Performed
- Ran the API test suite after the refactors.
- Ran Ruff checks on application and test code.
- Performed a local smoke test:
  - app startup
  - `/health`
  - `/ui/jobs` rendering
- Verified that the jobs inbox correctly shows an empty-state before the automation writes its first daily job file.

## Follow-Up Candidates
- Add an application status like `closed` or `removed`.
- Improve deduplication when the same job appears through multiple sources.
- Consider richer PDF styling or a controlled LaTeX backend if formatting quality becomes a stronger priority.
- Add a small seeded sample inbox fixture for faster manual UI demos.
