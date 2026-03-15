from collections import Counter
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.models.models import DocumentChunk, SourceDocument


@dataclass
class RetrievedChunk:
    document_name: str
    page_num: int
    text: str
    score: float


def _tokenize(text: str) -> list[str]:
    return [token.strip(".,:;()[]{}!?").lower() for token in text.split() if token.strip()]


def retrieve_evidence_chunks(db: Session, query: str, top_k: int = 8, allowed_docs: set[str] | None = None) -> list[RetrievedChunk]:
    query_terms = _tokenize(query)
    if not query_terms:
        return []

    term_counter = Counter(query_terms)

    rows = db.query(DocumentChunk, SourceDocument).join(SourceDocument, DocumentChunk.document_id == SourceDocument.id).all()
    scored: list[RetrievedChunk] = []
    for chunk, doc in rows:
        if allowed_docs and doc.name not in allowed_docs:
            continue
        chunk_terms = _tokenize(chunk.text)
        chunk_counter = Counter(chunk_terms)
        score = sum(chunk_counter[t] * w for t, w in term_counter.items())
        if score > 0:
            scored.append(RetrievedChunk(document_name=doc.name, page_num=chunk.page_num, text=chunk.text, score=float(score)))

    scored.sort(key=lambda item: item.score, reverse=True)
    return scored[:top_k]
