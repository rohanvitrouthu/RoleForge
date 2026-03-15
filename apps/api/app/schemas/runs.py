from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.models.models import BaseResume, RunMode, RunStatus
from app.schemas.common import ORMBase


class LLMConfig(BaseModel):
    planner_backend: str | None = None
    planner_model: str | None = None
    writer_backend: str | None = None
    writer_model: str | None = None
    planner_temperature: float | None = None
    writer_temperature: float | None = None
    planner_max_tokens: int | None = None
    writer_max_tokens: int | None = None


class RunCreateRequest(BaseModel):
    mode: RunMode
    base_resume: BaseResume
    target_role: str = Field(min_length=1)
    company: str = Field(min_length=1)
    jd_text: str = Field(min_length=1)
    llm_config: LLMConfig | None = None


class RunCreateResponse(BaseModel):
    run_id: UUID
    status: RunStatus
    cached: bool = False


class RunRequirementOut(ORMBase):
    id: UUID
    rank: int
    requirement: str
    proof_criteria: str


class RunEvidenceOut(ORMBase):
    id: UUID
    requirement_id: UUID
    strength: str
    evidence_snippets: list[str]


class RunPlanOut(ORMBase):
    focus_requirements: list[str]
    summary_changes: dict
    skills_reorder: list[str]
    experience_edits: list[dict]
    projects_selected: list[str]


class RunArtifactOut(ORMBase):
    id: UUID
    artifact_type: str
    content_text: str | None
    storage_uri: str | None
    download_url: str | None = None
    created_at: datetime


class RunEventOut(ORMBase):
    id: UUID
    event_type: str
    payload: dict
    created_at: datetime


class RunDetailResponse(BaseModel):
    id: UUID
    mode: RunMode
    base_resume: BaseResume
    target_role: str
    company: str
    jd_text: str
    status: RunStatus
    error_message: str | None
    created_at: datetime
    updated_at: datetime
    requirements: list[RunRequirementOut]
    evidence: list[RunEvidenceOut]
    plan: RunPlanOut | None
    effective_llm_config: dict | None = None
    artifacts: list[RunArtifactOut]
    events: list[RunEventOut]
