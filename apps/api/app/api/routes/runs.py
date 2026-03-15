from __future__ import annotations

import asyncio
import json
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import SessionLocal, get_db
from app.models.models import Run, RunArtifact, RunEvent, RunEvidence, RunPlan, RunRequirement, RunStatus
from app.services.audit.events import EventNormalizer
from app.schemas.runs import RunCreateRequest, RunCreateResponse, RunDetailResponse
from app.services.pipeline.runner import PipelineRunner
from app.services.queue import enqueue_run_task
from app.services.storage.path_resolver import resolve_local_artifact_path

router = APIRouter()
event_normalizer = EventNormalizer()


def _extract_effective_llm_config(artifacts: list[RunArtifact]) -> dict[str, Any] | None:
    for artifact in reversed(artifacts):
        if artifact.artifact_type != "llm_effective_config" or not artifact.content_text:
            continue
        try:
            return json.loads(artifact.content_text)
        except json.JSONDecodeError:
            return None
    return None


def _execute_run_task(run_id: str, payload_data: dict[str, Any]) -> None:
    payload = RunCreateRequest.model_validate(payload_data)
    db = SessionLocal()
    try:
        runner = PipelineRunner(db)
        runner.run_pipeline(
            {
                "run_id": run_id,
                "mode": payload.mode.value,
                "base_resume": payload.base_resume.value,
                "target_role": payload.target_role,
                "company": payload.company,
                "jd_text": payload.jd_text,
                "llm_config": payload.llm_config.model_dump() if payload.llm_config else {},
            }
        )
    finally:
        db.close()


def _find_cached_run(db: Session, payload: RunCreateRequest) -> Run | None:
    return (
        db.query(Run)
        .filter(
            Run.base_resume == payload.base_resume,
            Run.mode == payload.mode,
            Run.jd_text == payload.jd_text,
            Run.status.in_([RunStatus.pending, RunStatus.running, RunStatus.completed, RunStatus.needs_review]),
        )
        .order_by(Run.updated_at.desc(), Run.created_at.desc())
        .first()
    )


@router.post("", response_model=RunCreateResponse)
def create_run(payload: RunCreateRequest, background_tasks: BackgroundTasks, request: Request, db: Session = Depends(get_db)) -> RunCreateResponse:
    settings = get_settings()
    if len(payload.jd_text) > settings.jd_max_chars:
        raise HTTPException(status_code=400, detail=f"jd_text exceeds max length {settings.jd_max_chars}")

    cached_run = _find_cached_run(db, payload)
    if cached_run:
        normalized = event_normalizer.next_payload(
            str(cached_run.id),
            "run.cache_hit",
            {"status": cached_run.status.value, "request_id": getattr(request.state, "request_id", None)},
            category="run",
            node="run",
            status="cache_hit",
        )
        db.add(RunEvent(run_id=cached_run.id, event_type="run.cache_hit", payload=normalized))
        db.commit()
        return RunCreateResponse(run_id=cached_run.id, status=cached_run.status, cached=True)

    run = Run(
        mode=payload.mode,
        base_resume=payload.base_resume,
        target_role=payload.target_role,
        company=payload.company,
        jd_text=payload.jd_text,
        status=RunStatus.pending,
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    normalized = event_normalizer.next_payload(
        str(run.id),
        "run.created",
        {"status": run.status.value, "request_id": getattr(request.state, "request_id", None)},
        category="run",
        node="run",
        status="created",
    )
    db.add(RunEvent(run_id=run.id, event_type="run.created", payload=normalized))
    db.commit()

    payload_data = payload.model_dump(mode="json")
    execution_backend = settings.run_execution_backend.lower().strip()
    if execution_backend == "rq":
        try:
            job_id = enqueue_run_task(run.id, payload_data)
            enqueued = event_normalizer.next_payload(
                str(run.id),
                "run.enqueued",
                {"backend": "rq", "job_id": job_id, "request_id": getattr(request.state, "request_id", None)},
                category="run",
                node="run",
                status="enqueued",
            )
            db.add(RunEvent(run_id=run.id, event_type="run.enqueued", payload=enqueued))
            db.commit()
        except Exception as exc:  # noqa: BLE001
            if not settings.rq_enqueue_fail_open:
                raise HTTPException(status_code=503, detail="failed to enqueue run") from exc
            fallback = event_normalizer.next_payload(
                str(run.id),
                "run.enqueue_fallback",
                {"backend": "background", "reason": "rq_enqueue_failed", "request_id": getattr(request.state, "request_id", None)},
                category="run",
                node="run",
                status="fallback",
            )
            db.add(RunEvent(run_id=run.id, event_type="run.enqueue_fallback", payload=fallback))
            db.commit()
            background_tasks.add_task(_execute_run_task, str(run.id), payload_data)
    else:
        background_tasks.add_task(_execute_run_task, str(run.id), payload_data)
    return RunCreateResponse(run_id=run.id, status=run.status, cached=False)


@router.get("/{run_id}", response_model=RunDetailResponse)
def get_run(run_id: uuid.UUID, db: Session = Depends(get_db)) -> RunDetailResponse:
    run = db.get(Run, run_id)
    if not run:
        raise HTTPException(status_code=404, detail="run not found")

    requirements = db.query(RunRequirement).filter(RunRequirement.run_id == run_id).order_by(RunRequirement.rank.asc()).all()
    evidence = db.query(RunEvidence).filter(RunEvidence.run_id == run_id).all()
    plan = db.query(RunPlan).filter(RunPlan.run_id == run_id).first()
    artifacts = db.query(RunArtifact).filter(RunArtifact.run_id == run_id).order_by(RunArtifact.created_at.asc()).all()
    events = db.query(RunEvent).filter(RunEvent.run_id == run_id).order_by(RunEvent.created_at.asc()).all()
    effective_llm_config = _extract_effective_llm_config(artifacts)

    artifact_items = []
    for artifact in artifacts:
        artifact_items.append(
            {
                "id": artifact.id,
                "artifact_type": artifact.artifact_type,
                "content_text": artifact.content_text,
                "storage_uri": artifact.storage_uri,
                "download_url": f"/runs/{run_id}/artifacts/{artifact.id}/download" if artifact.storage_uri else None,
                "created_at": artifact.created_at,
            }
        )

    return RunDetailResponse(
        id=run.id,
        mode=run.mode,
        base_resume=run.base_resume,
        target_role=run.target_role,
        company=run.company,
        jd_text=run.jd_text,
        status=run.status,
        error_message=run.error_message,
        created_at=run.created_at,
        updated_at=run.updated_at,
        requirements=requirements,
        evidence=evidence,
        plan=plan,
        effective_llm_config=effective_llm_config,
        artifacts=artifact_items,
        events=events,
    )


@router.get("/{run_id}/artifacts/{artifact_id}/download")
def download_artifact(run_id: uuid.UUID, artifact_id: uuid.UUID, db: Session = Depends(get_db)):
    artifact = (
        db.query(RunArtifact)
        .filter(RunArtifact.id == artifact_id, RunArtifact.run_id == run_id)
        .first()
    )
    if not artifact or not artifact.storage_uri:
        raise HTTPException(status_code=404, detail="artifact not found")

    settings = get_settings()
    try:
        resolved = resolve_local_artifact_path(settings.artifacts_root, artifact.storage_uri)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if not resolved.exists() or not resolved.is_file():
        raise HTTPException(status_code=404, detail="artifact file missing")

    media_type = "application/octet-stream"
    suffix = resolved.suffix.lower()
    if suffix == ".pdf":
        media_type = "application/pdf"
    elif suffix == ".tex":
        media_type = "application/x-tex"
    elif suffix == ".json":
        media_type = "application/json"
    elif suffix in {".log", ".txt"}:
        media_type = "text/plain"

    return FileResponse(
        path=str(resolved),
        media_type=media_type,
        filename=Path(artifact.storage_uri).name,
    )


@router.get("/{run_id}/events")
async def stream_run_events(run_id: uuid.UUID):
    async def event_generator():
        last_seen: datetime | None = None
        sent_keepalive = 0
        while True:
            db = SessionLocal()
            try:
                query = db.query(RunEvent).filter(RunEvent.run_id == run_id)
                if last_seen:
                    query = query.filter(RunEvent.created_at > last_seen)
                rows = query.order_by(RunEvent.created_at.asc()).all()

                for row in rows:
                    last_seen = row.created_at
                    yield f"event: {row.event_type}\ndata: {json.dumps(row.payload)}\n\n"

                sent_keepalive += 1
                if sent_keepalive % 10 == 0:
                    yield "event: keepalive\ndata: {}\n\n"

                run = db.get(Run, run_id)
                if not run:
                    yield "event: error\ndata: {\"message\":\"run not found\"}\n\n"
                    break
                if run.status in {RunStatus.completed, RunStatus.failed, RunStatus.needs_review}:
                    yield f"event: terminal\ndata: {json.dumps({'status': run.status.value})}\n\n"
                    break
            finally:
                db.close()

            await asyncio.sleep(1)

    headers = {"Cache-Control": "no-cache", "Connection": "keep-alive"}
    return StreamingResponse(event_generator(), media_type="text/event-stream", headers=headers)
