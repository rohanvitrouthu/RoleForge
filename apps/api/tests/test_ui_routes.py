from __future__ import annotations

import uuid

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models.models import BaseResume, Run, RunArtifact, RunMode, RunStatus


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
            assert client.get("/ui/tailor").status_code == 200
            assert client.get("/ui/sources").status_code == 200
            assert client.get("/ui/applications").status_code == 200
            assert client.get("/ui/settings").status_code == 200
    finally:
        app.dependency_overrides.clear()


def test_ui_tailor_submit_redirects_to_run(monkeypatch) -> None:
    TestingSessionLocal = _setup_db()

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    class _Created:
        run_id = uuid.uuid4()
        status = RunStatus.pending
        cached = False

    def _fake_create_run(payload, background_tasks, request, db):
        return _Created()

    monkeypatch.setattr("app.ui.routes.api_create_run", _fake_create_run)
    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            resp = client.post(
                "/ui/tailor",
                data={
                    "mode": "resume_only",
                    "base_resume": "A",
                    "target_role": "Role",
                    "company": "Company",
                    "jd_text": "Need Python SQL",
                },
                follow_redirects=False,
            )
            assert resp.status_code == 303
            assert resp.headers["location"].startswith(f"/ui/runs/{_Created.run_id}")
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
                content_text='{"planner":{"backend":"ollama","model":"qwen2.5:7b-instruct"},"writer":{"backend":"anthropic","model":"claude-3-5-sonnet-latest"}}',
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
            assert "qwen2.5:7b-instruct" in resp.text
            assert "claude-3-5-sonnet-latest" in resp.text
    finally:
        app.dependency_overrides.clear()
