`automation-output/` is the contract between Codex Automations and the local RoleForge review UI.

Expected layout:

- `config/job_search.md`
  - Human-edited search preferences used by the automation.
- `jobs/<YYYY-MM-DD>/jobs.json`
  - Daily normalized job feed consumed by `/ui/jobs`.
- `jobs/<YYYY-MM-DD>/summary.md`
  - Optional daily summary for inbox review and debugging.

`jobs.json` may be either a JSON array or an object with a top-level `jobs` array.
Each job should include at least:

- `company`
- `role` or `title`
- `job_description` or `jd_text`

Recommended extra fields:

- `url`
- `source`
- `location`
- `posted_date`
- `seniority`
- `fit_note`
