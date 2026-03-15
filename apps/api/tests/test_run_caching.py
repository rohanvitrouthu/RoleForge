from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models.models import Run, RunEvent


def _payload(jd_text: str) -> dict:
    return {
        "mode": "resume_only",
        "base_resume": "A",
        "target_role": "Senior Data Engineer",
        "company": "ExampleCo",
        "jd_text": jd_text,
        "llm_config": {
            "planner_backend": "mock",
            "planner_model": "planner-small",
            "writer_backend": "mock",
            "writer_model": "writer-large",
        },
    }


def test_create_run_cache_hit_reuses_existing_run(monkeypatch) -> None:
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    Base.metadata.create_all(engine)

    calls: list[str] = []

    def _fake_execute(run_id, payload):
        calls.append(str(run_id))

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
            first = client.post("/runs", json=_payload("Need python sql etl"))
            assert first.status_code == 200
            first_body = first.json()
            assert first_body["cached"] is False
            assert len(calls) == 1

            second = client.post("/runs", json=_payload("Need python sql etl"))
            assert second.status_code == 200
            second_body = second.json()
            assert second_body["cached"] is True
            assert second_body["run_id"] == first_body["run_id"]
            assert len(calls) == 1

        with Session(engine) as db:
            assert db.query(Run).count() == 1
            created = db.query(RunEvent).filter(RunEvent.event_type == "run.created").count()
            cache_hits = db.query(RunEvent).filter(RunEvent.event_type == "run.cache_hit").count()
            assert created == 1
            assert cache_hits == 1
    finally:
        app.dependency_overrides.clear()


def test_create_run_cache_miss_creates_new_run(monkeypatch) -> None:
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    Base.metadata.create_all(engine)

    calls: list[str] = []

    def _fake_execute(run_id, payload):
        calls.append(str(run_id))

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
            first = client.post("/runs", json=_payload("Need python sql etl"))
            assert first.status_code == 200
            first_body = first.json()
            assert first_body["cached"] is False

            second = client.post("/runs", json=_payload("Need distributed systems leadership"))
            assert second.status_code == 200
            second_body = second.json()
            assert second_body["cached"] is False
            assert second_body["run_id"] != first_body["run_id"]

        with Session(engine) as db:
            assert db.query(Run).count() == 2
            created = db.query(RunEvent).filter(RunEvent.event_type == "run.created").count()
            cache_hits = db.query(RunEvent).filter(RunEvent.event_type == "run.cache_hit").count()
            assert created == 2
            assert cache_hits == 0
            assert len(calls) == 2
    finally:
        app.dependency_overrides.clear()
