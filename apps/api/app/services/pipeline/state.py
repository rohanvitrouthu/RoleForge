from typing import TypedDict

from app.models.models import BaseResume, RunMode


class PipelineState(TypedDict, total=False):
    run_id: str
    mode: RunMode
    base_resume: BaseResume
    target_role: str
    company: str
    jd_text: str
    llm_config: dict

    requirements: list[dict]
    retrieved: dict
    evidence_map: dict
    customization_plan: dict
    resume_markdown: str
    cover_letter_markdown: str | None
    verifier_report: dict
    markdown_structure_report: dict
    ats_report: dict
    diff_report: dict
    artifacts: dict
    status: str
    error_message: str | None
