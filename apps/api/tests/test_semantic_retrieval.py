from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.db.base import Base
from app.models.models import DocumentChunk, SourceDocument
from app.services.retrieval.embeddings import embed_text
from app.services.retrieval.semantic import retrieve_semantic_evidence_chunks


def test_embed_text_is_deterministic_and_normalized() -> None:
    v1 = embed_text("Python SQL ETL")
    v2 = embed_text("Python SQL ETL")
    assert v1 == v2
    assert len(v1) == 256
    assert abs(sum(x * x for x in v1) - 1.0) < 1e-6


def test_semantic_retrieval_prefers_closest_chunk() -> None:
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        doc = SourceDocument(
            name="base_resume_a",
            version="v1",
            sha256="a" * 64,
            mime_type="application/pdf",
            storage_uri="/tmp/base_resume_a.pdf",
        )
        db.add(doc)
        db.flush()
        c1 = "Built Python SQL ETL pipelines for analytics."
        c2 = "Led frontend design system modernization."
        db.add_all(
            [
                DocumentChunk(
                    document_id=doc.id,
                    page_num=1,
                    chunk_index=0,
                    text=c1,
                    metadata_={},
                    embedding=embed_text(c1),
                    embedding_vec=embed_text(c1),
                ),
                DocumentChunk(
                    document_id=doc.id,
                    page_num=1,
                    chunk_index=1,
                    text=c2,
                    metadata_={},
                    embedding=embed_text(c2),
                    embedding_vec=embed_text(c2),
                ),
            ]
        )
        db.commit()

        out = retrieve_semantic_evidence_chunks(
            db,
            "Need python sql and etl experience",
            top_k=1,
            allowed_docs={"base_resume_a"},
        )

        assert len(out) == 1
        assert "Python SQL ETL" in out[0].text
