from __future__ import annotations

import json
import uuid
from datetime import date
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, Form, HTTPException, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.api.routes.runs import create_run as api_create_run
from app.core.config import get_settings
from app.db.session import get_db
from app.models.models import (
    Application,
    ApplicationStatus,
    BaseResume,
    Run,
    RunArtifact,
    RunEvent,
    RunEvidence,
    RunMode,
    RunPlan,
    RunRequirement,
)
from app.schemas.runs import LLMConfig, RunCreateRequest
from app.services.ingest.pdf_ingest import ingest_source_pdf
from app.services.jobs.inbox import JobInbox, JobInboxEntry, load_job_inbox

router = APIRouter(include_in_schema=False)
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parents[1] / "templates"))


def _extract_effective_llm_config(artifacts: list[RunArtifact]) -> dict | None:
    for artifact in reversed(artifacts):
        if artifact.artifact_type != "llm_effective_config" or not artifact.content_text:
            continue
        try:
            return json.loads(artifact.content_text)
        except json.JSONDecodeError:
            return None
    return None


def _load_jobs(inbox_date: str | None = None) -> JobInbox:
    settings = get_settings()
    return load_job_inbox(settings.automation_output_root, requested_date=inbox_date)


def _jobs_context(inbox: JobInbox, **extra):
    context = {
        "jobs": inbox.jobs,
        "selected_date": inbox.selected_date,
        "available_dates": inbox.available_dates,
        "jobs_source_path": str(inbox.source_path) if inbox.source_path else None,
        "message": "",
        "error": "",
        "submitted_runs": [],
    }
    context.update(extra)
    return context


def _find_existing_application(db: Session, job: JobInboxEntry) -> Application | None:
    candidates = (
        db.query(Application)
        .filter(Application.company == job.company, Application.role == job.role)
        .order_by(Application.updated_at.desc(), Application.created_at.desc())
        .all()
    )
    if not candidates:
        return None

    if job.url:
        for item in candidates:
            links = item.links or {}
            if links.get("job_url") == job.url:
                return item
    return candidates[0]


def _upsert_application_from_job(
    db: Session,
    *,
    job: JobInboxEntry,
    run_id: uuid.UUID,
    base_resume: BaseResume,
    wants_cover_letter: bool,
    inbox_date: str | None,
) -> Application:
    item = _find_existing_application(db, job)
    notes = [job.fit_note] if job.fit_note else []
    notes.append(f"Review inbox submission; cover letter={'yes' if wants_cover_letter else 'no'}")
    links = {
        "job_url": job.url,
        "source": job.source,
        "inbox_date": inbox_date,
        "posted_date": job.posted_date,
        "location": job.location,
    }
    links = {key: value for key, value in links.items() if value}

    if item is None:
        item = Application(
            date_applied=date.today(),
            company=job.company,
            role=job.role,
            status=ApplicationStatus.draft,
            base_resume_used=base_resume,
            run_id=run_id,
            notes="\n".join(notes),
            links=links or None,
        )
        db.add(item)
    else:
        item.date_applied = date.today()
        item.status = ApplicationStatus.draft
        item.base_resume_used = base_resume
        item.run_id = run_id
        item.notes = "\n".join(notes)
        item.links = links or item.links

    db.commit()
    db.refresh(item)
    return item


@router.get("/")
def home(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="home.html",
        context={},
    )


@router.get("/ui/jobs")
def jobs_page(request: Request, inbox_date: str = ""):
    inbox = _load_jobs(inbox_date or None)
    return templates.TemplateResponse(
        request=request,
        name="jobs.html",
        context=_jobs_context(inbox),
    )


@router.post("/ui/jobs/submit")
async def jobs_submit(
    request: Request,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    form = await request.form()
    inbox_date = str(form.get("inbox_date") or "").strip() or None
    inbox = _load_jobs(inbox_date)
    selected_job_ids = {str(value) for value in form.getlist("selected_job_ids")}
    if not selected_job_ids:
        return templates.TemplateResponse(
            request=request,
            name="jobs.html",
            context=_jobs_context(inbox, error="Select at least one job to generate tailored documents."),
            status_code=400,
        )

    jobs_by_id = {job.id: job for job in inbox.jobs}
    submitted_runs = []
    skipped_jobs = []

    for job_id in selected_job_ids:
        job = jobs_by_id.get(job_id)
        if not job:
            continue
        if not job.ready_for_generation:
            skipped_jobs.append(f"{job.company} - {job.role}: missing job description text")
            continue

        base_resume = str(form.get(f"base_resume_{job_id}") or "A").strip().upper()
        wants_cover_letter = bool(form.get(f"cover_letter_{job_id}"))
        payload = RunCreateRequest(
            mode=RunMode.resume_cover_letter if wants_cover_letter else RunMode.resume_only,
            base_resume=BaseResume(base_resume),
            target_role=job.role,
            company=job.company,
            jd_text=job.jd_text or "",
            llm_config=LLMConfig(),
        )
        created = api_create_run(payload=payload, background_tasks=background_tasks, request=request, db=db)
        application = _upsert_application_from_job(
            db,
            job=job,
            run_id=created.run_id,
            base_resume=BaseResume(base_resume),
            wants_cover_letter=wants_cover_letter,
            inbox_date=inbox.selected_date,
        )
        submitted_runs.append(
            {
                "run_id": created.run_id,
                "application_id": application.id,
                "company": job.company,
                "role": job.role,
                "cached": created.cached,
                "cover_letter": wants_cover_letter,
                "base_resume": base_resume,
            }
        )

    message = ""
    error = ""
    if submitted_runs:
        message = f"Queued {len(submitted_runs)} tailoring run(s) from the job inbox."
    if skipped_jobs and not submitted_runs:
        error = "None of the selected jobs were ready for generation."
    elif skipped_jobs:
        error = "Some jobs were skipped: " + "; ".join(skipped_jobs)

    return templates.TemplateResponse(
        request=request,
        name="jobs.html",
        context=_jobs_context(inbox, message=message, error=error, submitted_runs=submitted_runs),
        status_code=200 if submitted_runs else 400,
    )


@router.get("/ui/tailor")
def tailor_page():
    return RedirectResponse(url="/ui/jobs", status_code=307)


@router.get("/ui/runs/{run_id}")
def run_detail_page(run_id: uuid.UUID, request: Request, db: Session = Depends(get_db), cached: int = 0):
    run = db.get(Run, run_id)
    if not run:
        raise HTTPException(status_code=404, detail="run not found")

    requirements = db.query(RunRequirement).filter(RunRequirement.run_id == run_id).order_by(RunRequirement.rank.asc()).all()
    evidence = db.query(RunEvidence).filter(RunEvidence.run_id == run_id).all()
    plan = db.query(RunPlan).filter(RunPlan.run_id == run_id).first()
    artifacts = db.query(RunArtifact).filter(RunArtifact.run_id == run_id).order_by(RunArtifact.created_at.asc()).all()
    events = db.query(RunEvent).filter(RunEvent.run_id == run_id).order_by(RunEvent.created_at.asc()).all()
    effective_llm_config = _extract_effective_llm_config(artifacts)

    return templates.TemplateResponse(
        request=request,
        name="run_detail.html",
        context={
            "run": run,
            "requirements": requirements,
            "evidence": evidence,
            "plan": plan,
            "artifacts": artifacts,
            "events": events,
            "effective_llm_config": effective_llm_config,
            "cached": bool(cached),
        },
    )


@router.get("/ui/sources")
def sources_page(request: Request, db: Session = Depends(get_db), message: str = "", error: str = ""):
    docs = db.query(Run).order_by(Run.created_at.desc()).limit(20).all()
    return templates.TemplateResponse(
        request=request,
        name="sources.html",
        context={"message": message, "error": error, "recent_runs": docs},
    )


@router.post("/ui/sources/ingest")
def ingest_source_from_path(
    request: Request,
    db: Session = Depends(get_db),
    name: str = Form(...),
    version: str = Form(...),
    path: str = Form(...),
):
    try:
        ingest_source_pdf(db, name=name, version=version, path=path)
        db.commit()
        return RedirectResponse(url="/ui/sources?message=Source+ingested", status_code=303)
    except Exception as exc:  # noqa: BLE001
        return templates.TemplateResponse(
            request=request,
            name="sources.html",
            context={"message": "", "error": str(exc), "recent_runs": db.query(Run).order_by(Run.created_at.desc()).limit(20).all()},
            status_code=400,
        )


@router.get("/ui/applications")
def applications_page(request: Request, db: Session = Depends(get_db), message: str = "", error: str = ""):
    items = db.query(Application).order_by(Application.date_applied.desc(), Application.created_at.desc()).all()
    return templates.TemplateResponse(
        request=request,
        name="applications.html",
        context={"items": items, "message": message, "error": error, "today": date.today().isoformat()},
    )


@router.post("/ui/applications")
def applications_create(
    request: Request,
    db: Session = Depends(get_db),
    date_applied: str = Form(...),
    company: str = Form(...),
    role: str = Form(...),
    status: str = Form(...),
    base_resume_used: str = Form(...),
    notes: str = Form(""),
):
    try:
        item = Application(
            date_applied=date.fromisoformat(date_applied),
            company=company,
            role=role,
            status=ApplicationStatus(status),
            base_resume_used=BaseResume(base_resume_used),
            notes=notes or None,
            links=None,
        )
        db.add(item)
        db.commit()
        return RedirectResponse(url="/ui/applications?message=Application+saved", status_code=303)
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        return templates.TemplateResponse(
            request=request,
            name="applications.html",
            context={
                "items": db.query(Application).order_by(Application.date_applied.desc(), Application.created_at.desc()).all(),
                "message": "",
                "error": str(exc),
                "today": date.today().isoformat(),
            },
            status_code=400,
        )


@router.post("/ui/applications/{application_id}/status")
def applications_update_status(application_id: uuid.UUID, status: str = Form(...), db: Session = Depends(get_db)):
    item = db.get(Application, application_id)
    if not item:
        raise HTTPException(status_code=404, detail="application not found")
    item.status = ApplicationStatus(status)
    db.commit()
    return RedirectResponse(url="/ui/applications?message=Status+updated", status_code=303)


@router.post("/ui/applications/{application_id}/delete")
def applications_delete(application_id: uuid.UUID, db: Session = Depends(get_db)):
    item = db.get(Application, application_id)
    if not item:
        raise HTTPException(status_code=404, detail="application not found")
    db.delete(item)
    db.commit()
    return RedirectResponse(url="/ui/applications?message=Application+deleted", status_code=303)


@router.get("/ui/settings")
def settings_page(request: Request):
    settings = get_settings()
    return templates.TemplateResponse(
        request=request,
        name="settings.html",
        context={
            "settings_json": json.dumps(
                {
                    "retrieval_backend": settings.retrieval_backend,
                    "pdf_render_backend": settings.pdf_render_backend,
                    "database_url": settings.database_url,
                    "artifacts_root": settings.artifacts_root,
                    "automation_output_root": settings.automation_output_root,
                    "default_llm_backend": settings.default_llm_backend,
                    "default_llm_model": settings.default_llm_model,
                    "llm_max_output_tokens": settings.llm_max_output_tokens,
                    "llm_reasoning_effort": settings.llm_reasoning_effort,
                    "semantic_min_similarity": settings.semantic_min_similarity,
                    "ats_min_keyword_coverage": settings.ats_min_keyword_coverage,
                },
                indent=2,
            )
        },
    )
