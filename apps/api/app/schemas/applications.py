from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.models.models import ApplicationStatus, BaseResume
from app.schemas.common import ORMBase


class ApplicationCreateRequest(BaseModel):
    date_applied: date
    company: str = Field(min_length=1)
    role: str = Field(min_length=1)
    status: ApplicationStatus
    base_resume_used: BaseResume
    run_id: UUID | None = None
    notes: str | None = None
    links: dict | None = None


class ApplicationUpdateRequest(BaseModel):
    date_applied: date | None = None
    company: str | None = None
    role: str | None = None
    status: ApplicationStatus | None = None
    base_resume_used: BaseResume | None = None
    run_id: UUID | None = None
    notes: str | None = None
    links: dict | None = None


class ApplicationOut(ORMBase):
    id: UUID
    date_applied: date
    company: str
    role: str
    status: ApplicationStatus
    base_resume_used: BaseResume
    run_id: UUID | None
    notes: str | None
    links: dict | None
    created_at: datetime
    updated_at: datetime


class ApplicationsListResponse(BaseModel):
    items: list[ApplicationOut]
