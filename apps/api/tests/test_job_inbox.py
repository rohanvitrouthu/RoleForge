from __future__ import annotations

import json

from app.services.jobs.inbox import load_job_inbox


def test_load_job_inbox_picks_latest_day_and_normalizes_jobs(tmp_path) -> None:
    older_dir = tmp_path / "jobs" / "2026-03-14"
    newer_dir = tmp_path / "jobs" / "2026-03-15"
    older_dir.mkdir(parents=True)
    newer_dir.mkdir(parents=True)
    (older_dir / "jobs.json").write_text("[]", encoding="utf-8")
    (newer_dir / "jobs.json").write_text(
        json.dumps(
            {
                "jobs": [
                    {
                        "company": "ExampleCo",
                        "role": "Senior Data Engineer",
                        "location": "Remote",
                        "posted_date": "2026-03-15",
                        "source": "Example Board",
                        "url": "https://example.com/jobs/1",
                        "seniority": "Senior",
                        "fit_note": "Strong Python and SQL match.",
                        "job_description": "Need Python, SQL, orchestration, and cloud experience.",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    inbox = load_job_inbox(tmp_path)

    assert inbox.selected_date == "2026-03-15"
    assert inbox.available_dates == ["2026-03-15", "2026-03-14"]
    assert len(inbox.jobs) == 1
    assert inbox.jobs[0].company == "ExampleCo"
    assert inbox.jobs[0].role == "Senior Data Engineer"
    assert inbox.jobs[0].ready_for_generation is True


def test_load_job_inbox_marks_missing_jd_text_as_not_ready(tmp_path) -> None:
    job_dir = tmp_path / "jobs" / "2026-03-15"
    job_dir.mkdir(parents=True)
    (job_dir / "jobs.json").write_text(
        json.dumps(
            [
                {
                    "company": "NoDesc Inc",
                    "title": "Data Engineer",
                    "url": "https://example.com/jobs/2",
                }
            ]
        ),
        encoding="utf-8",
    )

    inbox = load_job_inbox(tmp_path, requested_date="2026-03-15")

    assert len(inbox.jobs) == 1
    assert inbox.jobs[0].role == "Data Engineer"
    assert inbox.jobs[0].ready_for_generation is False
