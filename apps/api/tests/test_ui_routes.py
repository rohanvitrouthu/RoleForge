from __future__ import annotations

import uuid
import json
from datetime import date

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models.models import Application, ApplicationStatus, BaseResume, Run, RunArtifact, RunMode, RunStatus
from app.services.jobs.inbox import load_job_inbox


def _setup_db():
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    Base.metadata.create_all(engine)
    return TestingSessionLocal


def test_ui_pages_render() -> None:
    TestingSessionLocal = _setup_db()

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            assert client.get("/").status_code == 200
            assert client.get("/ui/jobs").status_code == 200
            assert client.get("/ui/tailor", follow_redirects=False).status_code == 307
            assert client.get("/ui/sources").status_code == 200
            assert client.get("/ui/applications").status_code == 200
            assert client.get("/ui/settings").status_code == 200
    finally:
        app.dependency_overrides.clear()


def test_jobs_page_renders_automation_inbox(monkeypatch, tmp_path) -> None:
    TestingSessionLocal = _setup_db()
    automation_root = tmp_path / "automation-output"
    job_dir = automation_root / "jobs" / "2026-03-15"
    job_dir.mkdir(parents=True)
    (job_dir / "jobs.json").write_text(
        json.dumps(
            {
                "jobs": [
                    {
                        "company": "ExampleCo",
                        "role": "Senior Data Engineer",
                        "location": "Remote",
                        "fit_note": "Strong SQL fit.",
                        "job_description": "Need Python, SQL, and cloud.",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("AUTOMATION_OUTPUT_ROOT", str(automation_root))
    get_settings.cache_clear()

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            resp = client.get("/ui/jobs")
            assert resp.status_code == 200
            assert "Job Review Inbox" in resp.text
            assert "ExampleCo" in resp.text
            assert "Senior Data Engineer" in resp.text
            assert "Strong SQL fit." in resp.text
    finally:
        app.dependency_overrides.clear()
        get_settings.cache_clear()


def test_jobs_submit_queues_selected_runs(monkeypatch, tmp_path) -> None:
    TestingSessionLocal = _setup_db()
    automation_root = tmp_path / "automation-output"
    job_dir = automation_root / "jobs" / "2026-03-15"
    job_dir.mkdir(parents=True)
    (job_dir / "jobs.json").write_text(
        json.dumps(
            {
                "jobs": [
                    {
                        "company": "ExampleCo",
                        "role": "Senior Data Engineer",
                        "job_description": "Need Python, SQL, orchestration, and cloud.",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("AUTOMATION_OUTPUT_ROOT", str(automation_root))
    get_settings.cache_clear()

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    created_runs = []
    created_run_id = uuid.uuid4()

    class _Created:
        status = RunStatus.pending
        cached = False

        def __init__(self) -> None:
            self.run_id = created_run_id

    def _fake_create_run(payload, background_tasks, request, db):
        created_runs.append(payload)
        return _Created()

    inbox = load_job_inbox(automation_root, requested_date="2026-03-15")
    job_id = inbox.jobs[0].id
    monkeypatch.setattr("app.ui.routes.api_create_run", _fake_create_run)
    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            resp = client.post(
                "/ui/jobs/submit",
                data={
                    "inbox_date": "2026-03-15",
                    "selected_job_ids": job_id,
                    f"base_resume_{job_id}": "B",
                    f"cover_letter_{job_id}": "on",
                },
            )
            assert resp.status_code == 200
            assert "Queued 1 tailoring run(s)" in resp.text

        assert len(created_runs) == 1
        assert created_runs[0].company == "ExampleCo"
        assert created_runs[0].target_role == "Senior Data Engineer"
        assert created_runs[0].base_resume == BaseResume.B
        assert created_runs[0].mode == RunMode.resume_cover_letter
        with TestingSessionLocal() as db:
            items = db.query(Application).all()
            assert len(items) == 1
            assert items[0].company == "ExampleCo"
            assert items[0].role == "Senior Data Engineer"
            assert items[0].base_resume_used == BaseResume.B
            assert items[0].run_id == created_run_id
            assert items[0].links["inbox_date"] == "2026-03-15"
    finally:
        app.dependency_overrides.clear()
        get_settings.cache_clear()


def test_applications_page_can_delete_entry() -> None:
    TestingSessionLocal = _setup_db()

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    with TestingSessionLocal() as db:
        item = Application(
            company="ExampleCo",
            role="Senior Data Engineer",
            date_applied=date(2026, 3, 15),
            status=ApplicationStatus.draft,
            base_resume_used=BaseResume.A,
            notes="Posting may be closed",
            links={"job_url": "https://example.com/jobs/1"},
        )
        db.add(item)
        db.commit()
        application_id = item.id

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            resp = client.post(f"/ui/applications/{application_id}/delete", follow_redirects=False)
            assert resp.status_code == 303
            assert resp.headers["location"].startswith("/ui/applications")

        with TestingSessionLocal() as db:
            assert db.query(Application).count() == 0
    finally:
        app.dependency_overrides.clear()


def test_run_detail_page_shows_effective_llm_config() -> None:
    TestingSessionLocal = _setup_db()

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    with TestingSessionLocal() as db:
        run = Run(
            mode=RunMode.resume_only,
            base_resume=BaseResume.A,
            target_role="Role",
            company="Company",
            jd_text="Need Python SQL",
            status=RunStatus.completed,
        )
        db.add(run)
        db.flush()
        db.add(
            RunArtifact(
                run_id=run.id,
                artifact_type="llm_effective_config",
                storage_uri=None,
                content_text='{"backend":"openai","model":"gpt-5.4","max_output_tokens":3200,"reasoning_effort":"medium","timeout_sec":120}',
            )
        )
        db.commit()
        run_id = run.id

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            resp = client.get(f"/ui/runs/{run_id}")
            assert resp.status_code == 200
            assert "Effective LLM Config" in resp.text
            assert "gpt-5.4" in resp.text
            assert "openai" in resp.text
    finally:
        app.dependency_overrides.clear()
