from __future__ import annotations

import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.models import Application
from app.schemas.applications import (
    ApplicationCreateRequest,
    ApplicationsListResponse,
    ApplicationOut,
    ApplicationUpdateRequest,
)

router = APIRouter()


@router.get("", response_model=ApplicationsListResponse)
def list_applications(
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    status: str | None = Query(default=None),
    company: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> ApplicationsListResponse:
    query = db.query(Application)
    if date_from:
        query = query.filter(Application.date_applied >= date_from)
    if date_to:
        query = query.filter(Application.date_applied <= date_to)
    if status:
        query = query.filter(Application.status == status)
    if company:
        query = query.filter(Application.company.ilike(f"%{company}%"))

    items = query.order_by(Application.date_applied.desc(), Application.created_at.desc()).all()
    return ApplicationsListResponse(items=items)


@router.post("", response_model=ApplicationOut)
def create_application(payload: ApplicationCreateRequest, db: Session = Depends(get_db)) -> ApplicationOut:
    item = Application(**payload.model_dump())
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


@router.patch("/{application_id}", response_model=ApplicationOut)
def update_application(application_id: uuid.UUID, payload: ApplicationUpdateRequest, db: Session = Depends(get_db)) -> ApplicationOut:
    item = db.get(Application, application_id)
    if not item:
        raise HTTPException(status_code=404, detail="application not found")

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(item, field, value)
    db.commit()
    db.refresh(item)
    return item


@router.delete("/{application_id}", status_code=204)
def delete_application(application_id: uuid.UUID, db: Session = Depends(get_db)) -> Response:
    item = db.get(Application, application_id)
    if not item:
        raise HTTPException(status_code=404, detail="application not found")

    db.delete(item)
    db.commit()
    return Response(status_code=204)
