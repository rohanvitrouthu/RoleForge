from pathlib import Path

from pypdf import PdfReader
from sqlalchemy.orm import Session

from app.models.models import DocumentChunk, SourceDocument
from app.core.config import get_settings
from app.services.retrieval.embeddings import embed_text
from app.services.storage.factory import get_storage_adapter
from app.utils.hash import sha256_file
from app.utils.text import chunk_text


def extract_pdf_pages(path: Path) -> list[str]:
    reader = PdfReader(str(path))
    pages: list[str] = []
    for page in reader.pages:
        pages.append(page.extract_text() or "")
    return pages


def ingest_source_pdf(db: Session, name: str, version: str, path: str) -> SourceDocument:
    source_path = Path(path)
    if not source_path.exists() or source_path.suffix.lower() != ".pdf":
        raise ValueError(f"invalid PDF path: {path}")

    storage = get_storage_adapter()
    sha = sha256_file(source_path)
    storage_uri = storage.copy_file(source_path, f"sources/{name}/{version}/{source_path.name}")

    existing = (
        db.query(SourceDocument)
        .filter(SourceDocument.name == name, SourceDocument.version == version, SourceDocument.sha256 == sha)
        .first()
    )
    if existing:
        return existing

    doc = SourceDocument(name=name, version=version, sha256=sha, mime_type="application/pdf", storage_uri=storage_uri)
    db.add(doc)
    db.flush()

    settings = get_settings()
    pages = extract_pdf_pages(source_path)
    for page_num, page_text in enumerate(pages, start=1):
        for idx, chunk in enumerate(chunk_text(page_text)):
            embedding = embed_text(chunk, dim=settings.embedding_dim)
            db.add(
                DocumentChunk(
                    document_id=doc.id,
                    page_num=page_num,
                    chunk_index=idx,
                    text=chunk,
                    metadata_={"source": name, "version": version},
                    embedding=embedding,
                    embedding_vec=embedding,
                )
            )

    return doc
