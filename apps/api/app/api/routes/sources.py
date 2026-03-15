from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_db
from app.schemas.sources import SourceIngestRequest, SourceIngestResponse
from app.services.ingest.pdf_ingest import ingest_source_pdf

router = APIRouter()


@router.post("/ingest", response_model=SourceIngestResponse)
def ingest_sources(
    payload: SourceIngestRequest,
    db: Session = Depends(get_db),
    x_ingest_token: str | None = Header(default=None),
) -> SourceIngestResponse:
    settings = get_settings()
    if x_ingest_token != settings.ingest_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid ingest token")

    ingested: list[str] = []
    for item in payload.sources:
        doc = ingest_source_pdf(db, name=item.name, version=item.version, path=item.path)
        ingested.append(f"{doc.name}:{doc.version}")
    db.commit()
    return SourceIngestResponse(ingested=ingested)
