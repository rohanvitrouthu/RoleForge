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


@router.get("/")
def home(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="home.html",
        context={},
    )


@router.get("/ui/tailor")
def tailor_page(request: Request):
    settings = get_settings()
    return templates.TemplateResponse(
        request=request,
        name="tailor.html",
        context={
            "default_jd": "Need senior data engineer with Python, SQL, cloud, orchestration, stakeholder collaboration.",
            "default_role": "Senior Data Engineer",
            "default_company": "ExampleCo",
            "default_planner_backend": settings.default_planner_backend,
            "default_planner_model": settings.default_planner_model,
            "default_writer_backend": settings.default_writer_backend,
            "default_writer_model": settings.default_writer_model,
        },
    )


@router.post("/ui/tailor")
def tailor_submit(
    request: Request,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    mode: str = Form(...),
    base_resume: str = Form(...),
    target_role: str = Form(...),
    company: str = Form(...),
    jd_text: str = Form(...),
    planner_backend: str = Form(""),
    planner_model: str = Form(""),
    writer_backend: str = Form(""),
    writer_model: str = Form(""),
):
    settings = get_settings()
    payload = RunCreateRequest(
        mode=RunMode(mode),
        base_resume=BaseResume(base_resume),
        target_role=target_role,
        company=company,
        jd_text=jd_text,
        llm_config=LLMConfig(
            planner_backend=planner_backend or settings.default_planner_backend,
            planner_model=planner_model or settings.default_planner_model,
            writer_backend=writer_backend or settings.default_writer_backend,
            writer_model=writer_model or settings.default_writer_model,
            planner_temperature=settings.planner_temperature,
            writer_temperature=settings.writer_temperature,
            planner_max_tokens=settings.planner_max_tokens,
            writer_max_tokens=settings.writer_max_tokens,
        ),
    )
    created = api_create_run(payload=payload, background_tasks=background_tasks, request=request, db=db)
    suffix = "?cached=1" if created.cached else ""
    return RedirectResponse(url=f"/ui/runs/{created.run_id}{suffix}", status_code=303)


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
                    "run_execution_backend": settings.run_execution_backend,
                    "pdf_render_backend": settings.pdf_render_backend,
                    "default_planner_backend": settings.default_planner_backend,
                    "default_planner_model": settings.default_planner_model,
                    "default_writer_backend": settings.default_writer_backend,
                    "default_writer_model": settings.default_writer_model,
                    "planner_temperature": settings.planner_temperature,
                    "writer_temperature": settings.writer_temperature,
                    "planner_max_tokens": settings.planner_max_tokens,
                    "writer_max_tokens": settings.writer_max_tokens,
                    "semantic_min_similarity": settings.semantic_min_similarity,
                    "ats_min_keyword_coverage": settings.ats_min_keyword_coverage,
                },
                indent=2,
            )
        },
    )
