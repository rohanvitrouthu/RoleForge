from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass
class JobInboxEntry:
    id: str
    company: str
    role: str
    location: str | None
    posted_date: str | None
    source: str | None
    url: str | None
    seniority: str | None
    fit_note: str | None
    jd_text: str | None
    raw_payload: dict[str, Any]

    @property
    def ready_for_generation(self) -> bool:
        return bool(self.jd_text and self.jd_text.strip())


@dataclass
class JobInbox:
    selected_date: str | None
    available_dates: list[str]
    jobs: list[JobInboxEntry]
    source_path: Path | None


def _jobs_root(root: str | Path) -> Path:
    return Path(root).expanduser().resolve() / "jobs"


def _coerce_job_id(day: str, payload: dict[str, Any], index: int) -> str:
    seed = "||".join(
        [
            day,
            str(payload.get("company") or ""),
            str(payload.get("role") or payload.get("title") or ""),
            str(payload.get("url") or payload.get("job_url") or ""),
            str(index),
        ]
    )
    return hashlib.sha1(seed.encode("utf-8")).hexdigest()[:12]


def _normalize_jobs(day: str, payload: Any) -> list[JobInboxEntry]:
    if isinstance(payload, dict):
        raw_jobs = payload.get("jobs") or []
    elif isinstance(payload, list):
        raw_jobs = payload
    else:
        raw_jobs = []

    jobs: list[JobInboxEntry] = []
    for index, item in enumerate(raw_jobs):
        if not isinstance(item, dict):
            continue
        company = str(item.get("company") or "").strip()
        role = str(item.get("role") or item.get("title") or "").strip()
        if not company or not role:
            continue
        jd_text = (
            item.get("jd_text")
            or item.get("job_description")
            or item.get("description")
            or item.get("full_text")
        )
        if jd_text is not None:
            jd_text = str(jd_text).strip()
        jobs.append(
            JobInboxEntry(
                id=_coerce_job_id(day, item, index),
                company=company,
                role=role,
                location=str(item.get("location")).strip() if item.get("location") else None,
                posted_date=str(item.get("posted_date")).strip() if item.get("posted_date") else None,
                source=str(item.get("source")).strip() if item.get("source") else None,
                url=str(item.get("url") or item.get("job_url")).strip() if item.get("url") or item.get("job_url") else None,
                seniority=str(item.get("seniority")).strip() if item.get("seniority") else None,
                fit_note=str(item.get("fit_note")).strip() if item.get("fit_note") else None,
                jd_text=jd_text or None,
                raw_payload=item,
            )
        )
    return jobs


def load_job_inbox(root: str | Path, requested_date: str | None = None) -> JobInbox:
    jobs_root = _jobs_root(root)
    if not jobs_root.exists():
        return JobInbox(selected_date=None, available_dates=[], jobs=[], source_path=None)

    available_dates = sorted(
        [path.name for path in jobs_root.iterdir() if path.is_dir() and (path / "jobs.json").exists()],
        reverse=True,
    )
    if not available_dates:
        return JobInbox(selected_date=None, available_dates=[], jobs=[], source_path=None)

    selected_date = requested_date if requested_date in available_dates else available_dates[0]
    source_path = jobs_root / selected_date / "jobs.json"
    payload = json.loads(source_path.read_text(encoding="utf-8"))
    return JobInbox(
        selected_date=selected_date,
        available_dates=available_dates,
        jobs=_normalize_jobs(selected_date, payload),
        source_path=source_path,
    )
