from __future__ import annotations

import os
import json
import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.db.base import Base
from app.models.models import BaseResume, DocumentChunk, Run, RunArtifact, RunEvent, RunMode, RunStatus, SourceDocument
from app.services.pipeline.runner import PipelineRunner


@pytest.mark.integration
def test_pipeline_end_to_end_with_mock_models(tmp_path):
    db_url = os.getenv("TEST_DATABASE_URL")
    if not db_url:
        pytest.skip("TEST_DATABASE_URL not set")

    engine = create_engine(db_url)
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        doc_a = SourceDocument(
            name="base_resume_a",
            version="v1",
            sha256="a" * 64,
            mime_type="application/pdf",
            storage_uri="/tmp/base_resume_a.pdf",
        )
        doc_p = SourceDocument(
            name="portfolio_projects",
            version="v1",
            sha256="b" * 64,
            mime_type="application/pdf",
            storage_uri="/tmp/portfolio.pdf",
        )
        db.add_all([doc_a, doc_p])
        db.flush()

        db.add_all(
            [
                DocumentChunk(document_id=doc_a.id, page_num=1, chunk_index=0, text="Acme Corp Senior Engineer 2022 Java Spring", metadata_={}),
                DocumentChunk(document_id=doc_p.id, page_num=1, chunk_index=0, text="Built ETL orchestration project with Java Spring", metadata_={}),
            ]
        )

        run = Run(
            id=uuid.uuid4(),
            mode=RunMode.resume_only,
            base_resume=BaseResume.A,
            target_role="Senior Data Engineer",
            company="ExampleCo",
            jd_text="Need Python SQL ETL orchestration cloud",
            status=RunStatus.pending,
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
        )
        db.add(run)
        db.commit()

        os.environ["ARTIFACTS_ROOT"] = str(tmp_path)
        runner = PipelineRunner(db)
        output = runner.run_pipeline(
            {
                "run_id": str(run.id),
                "mode": "resume_only",
                "base_resume": "A",
                "target_role": run.target_role,
                "company": run.company,
                "jd_text": run.jd_text,
                "llm_config": {
                    "planner_backend": "mock",
                    "planner_model": "planner-small",
                    "writer_backend": "mock",
                    "writer_model": "writer-large",
                },
            }
        )

        assert output.get("resume_markdown")
        db.refresh(run)
        assert run.status == RunStatus.needs_review

        events = db.query(RunEvent).filter(RunEvent.run_id == run.id).all()
        event_types = {event.event_type for event in events}
        assert "verify_grounding.completed" in event_types
        assert "compile_pdf.skipped" in event_types
        verify_event = next(event for event in events if event.event_type == "verify_grounding.completed")
        assert verify_event.payload.get("schema_version") == "v2"
        assert verify_event.payload.get("correlation_id") == str(run.id)
        assert isinstance(verify_event.payload.get("sequence"), int)
        assert verify_event.payload.get("data", {}).get("checks_version") == "v2"

        verifier_artifact = (
            db.query(RunArtifact)
            .filter(RunArtifact.run_id == run.id, RunArtifact.artifact_type == "verifier_report")
            .first()
        )
        assert verifier_artifact is not None
        assert verifier_artifact.content_text is not None
        assert "UNSUPPORTED_SKILL" in verifier_artifact.content_text
        verifier_json = json.loads(verifier_artifact.content_text)
        assert "violations" in verifier_json
        assert "confidence_score" in verifier_json

        diff_artifact = (
            db.query(RunArtifact)
            .filter(RunArtifact.run_id == run.id, RunArtifact.artifact_type == "diff_report")
            .first()
        )
        assert diff_artifact is not None
        assert diff_artifact.content_text is not None
