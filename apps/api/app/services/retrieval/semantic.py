from __future__ import annotations

from sqlalchemy.orm import Session

from app.services.retrieval.embeddings import embed_text
from app.services.retrieval.keyword import RetrievedChunk
from app.models.models import DocumentChunk, SourceDocument


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    return float(sum(x * y for x, y in zip(a, b, strict=True)))


def retrieve_semantic_evidence_chunks(
    db: Session,
    query: str,
    *,
    top_k: int = 8,
    allowed_docs: set[str] | None = None,
    embedding_dim: int = 256,
    min_similarity: float = 0.05,
) -> list[RetrievedChunk]:
    query_embedding = embed_text(query, dim=embedding_dim)
    if not any(query_embedding):
        return []

    rows = db.query(DocumentChunk, SourceDocument).join(SourceDocument, DocumentChunk.document_id == SourceDocument.id).all()
    scored: list[RetrievedChunk] = []
    for chunk, doc in rows:
        if allowed_docs and doc.name not in allowed_docs:
            continue
        if not chunk.embedding:
            continue
        score = _cosine_similarity(query_embedding, list(chunk.embedding))
        if score >= min_similarity:
            scored.append(
                RetrievedChunk(
                    document_name=doc.name,
                    page_num=chunk.page_num,
                    text=chunk.text,
                    score=score,
                )
            )

    scored.sort(key=lambda item: item.score, reverse=True)
    return scored[:top_k]
