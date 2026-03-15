# Multi-Agent Implementation Backlog

## Stage 1: Planner/Writer Contract and Runtime Defaults
- Status: completed
- Make planner and writer configuration explicit in settings and request schema.
- Default planner to local Ollama and writer to Anthropic.
- Keep temperature and token limits centralized in config instead of exposing them in the UI.

## Stage 2: Local Planner Adapter
- Status: completed
- Add local planner role provider using Ollama chat API.
- Keep mock planner available for local fallback and tests.
- Require planner outputs to be structured JSON.

## Stage 3: Remote Writer Adapter
- Status: completed
- Add Anthropic writer role provider behind the shared abstraction.
- Keep vendor logic isolated from pipeline orchestration.
- Preserve the ability to swap writer providers later.

## Stage 4: Prompt Externalization
- Status: completed
- Move planner and writer prompts into versioned prompt files.
- Log prompt versions in run events.
- Separate requirement extraction, diff planning, resume writing, and cover letter writing prompts.

## Stage 5: Markdown-First Artifact Flow
- Status: completed
- Change generated resume and cover letter artifacts to Markdown.
- Verify grounding against Markdown content.
- Persist Markdown artifacts and compile them directly to PDF.

## Stage 6: Direct Markdown-to-PDF Rendering
- Status: completed
- Add a renderer boundary for direct PDF generation from Markdown.
- Keep rendering deterministic and isolated from LLM output.
- Produce resume and cover letter PDFs from Markdown artifacts.

## Stage 7: Test and Verification Sweep
- Status: completed
- Update tests to reflect Markdown-first generation.
- Add renderer-level validation.
- Run the full suite in the existing project virtualenv.

## Stage 8: Next Iterations
- Status: partially completed
- Add stronger planner schema validation and retries for malformed local-model JSON.
- Persist effective planner/writer config more explicitly in run detail views.
- Add richer Markdown resume structure enforcement before PDF rendering.
- Evaluate deterministic scraping tool integration behind the planner tool interface.
- Scraping remains intentionally deferred.
