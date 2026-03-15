from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models.models import RunEvent


def _payload() -> dict:
    return {
        "mode": "resume_only",
        "base_resume": "A",
        "target_role": "Senior Data Engineer",
        "company": "ExampleCo",
        "jd_text": "Need python sql etl",
        "llm_config": {
            "planner_backend": "mock",
            "planner_model": "planner-small",
            "writer_backend": "mock",
            "writer_model": "writer-large",
        },
    }


def _setup_db():
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    Base.metadata.create_all(engine)
    return engine, TestingSessionLocal


def test_create_run_rq_backend_enqueues(monkeypatch) -> None:
    engine, TestingSessionLocal = _setup_db()
    monkeypatch.setenv("RUN_EXECUTION_BACKEND", "rq")
    monkeypatch.setenv("RQ_ENQUEUE_FAIL_OPEN", "false")
    get_settings.cache_clear()

    enqueued: list[tuple[str, dict]] = []
    bg_called: list[str] = []

    def _fake_enqueue(run_id, payload_data):
        enqueued.append((str(run_id), payload_data))
        return "job-123"

    def _fake_execute(run_id, payload_data):
        bg_called.append(run_id)

    monkeypatch.setattr("app.api.routes.runs.enqueue_run_task", _fake_enqueue)
    monkeypatch.setattr("app.api.routes.runs._execute_run_task", _fake_execute)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            resp = client.post("/runs", json=_payload())
            assert resp.status_code == 200
            body = resp.json()
            assert body["cached"] is False

        assert len(enqueued) == 1
        assert len(bg_called) == 0

        with Session(engine) as db:
            event_types = {row.event_type for row in db.query(RunEvent).all()}
            assert "run.created" in event_types
            assert "run.enqueued" in event_types
    finally:
        app.dependency_overrides.clear()
        get_settings.cache_clear()


def test_create_run_rq_fail_open_falls_back(monkeypatch) -> None:
    engine, TestingSessionLocal = _setup_db()
    monkeypatch.setenv("RUN_EXECUTION_BACKEND", "rq")
    monkeypatch.setenv("RQ_ENQUEUE_FAIL_OPEN", "true")
    get_settings.cache_clear()

    bg_called: list[str] = []

    def _fake_enqueue(run_id, payload_data):
        raise RuntimeError("redis unavailable")

    def _fake_execute(run_id, payload_data):
        bg_called.append(run_id)

    monkeypatch.setattr("app.api.routes.runs.enqueue_run_task", _fake_enqueue)
    monkeypatch.setattr("app.api.routes.runs._execute_run_task", _fake_execute)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            resp = client.post("/runs", json=_payload())
            assert resp.status_code == 200

        assert len(bg_called) == 1
        with Session(engine) as db:
            event_types = {row.event_type for row in db.query(RunEvent).all()}
            assert "run.enqueue_fallback" in event_types
    finally:
        app.dependency_overrides.clear()
        get_settings.cache_clear()
