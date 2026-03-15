from __future__ import annotations

from pydantic import BaseModel, Field, ValidationError


class PlannerRequirementItem(BaseModel):
    rank: int = Field(ge=1)
    requirement: str = Field(min_length=3)
    proof_criteria: str = Field(min_length=3)


class PlannerRequirementsPayload(BaseModel):
    requirements: list[PlannerRequirementItem] = Field(min_length=1)


class PlannerExperienceEdit(BaseModel):
    target: str = Field(min_length=1)
    instruction: str = Field(min_length=3)


class PlannerDiffPlanPayload(BaseModel):
    focus_requirements: list[str] = Field(default_factory=list)
    summary_changes: dict = Field(default_factory=dict)
    skills_reorder: list[str] = Field(default_factory=list)
    experience_edits: list[PlannerExperienceEdit] = Field(default_factory=list)
    projects_selected: list[str] = Field(default_factory=list)


def normalize_requirements_payload(payload: dict) -> dict:
    validated = PlannerRequirementsPayload.model_validate(payload)
    unique: list[dict] = []
    seen: set[str] = set()
    ordered = sorted(validated.requirements, key=lambda item: (item.rank, item.requirement.lower()))
    for item in ordered:
        key = item.requirement.strip().lower()
        if key in seen:
            continue
        seen.add(key)
        unique.append(
            {
                "rank": len(unique) + 1,
                "requirement": item.requirement.strip(),
                "proof_criteria": item.proof_criteria.strip(),
            }
        )
    if not unique:
        raise ValidationError.from_exception_data("PlannerRequirementsPayload", [])
    return {"requirements": unique}


def normalize_diff_plan_payload(payload: dict) -> dict:
    validated = PlannerDiffPlanPayload.model_validate(payload)
    focus_requirements = [item.strip() for item in validated.focus_requirements if item.strip()]
    skills_reorder = [item.strip() for item in validated.skills_reorder if item.strip()]
    projects_selected = [item.strip() for item in validated.projects_selected if item.strip()]
    return {
        "focus_requirements": focus_requirements,
        "summary_changes": dict(validated.summary_changes),
        "skills_reorder": skills_reorder,
        "experience_edits": [item.model_dump() for item in validated.experience_edits],
        "projects_selected": projects_selected,
    }
