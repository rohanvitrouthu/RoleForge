from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.services.llm.contracts import normalize_customization_plan_payload, normalize_requirements_payload


def test_normalize_requirements_payload_dedupes_and_reranks() -> None:
    payload = {
        "requirements": [
            {"rank": 3, "requirement": "Build pipelines", "proof_criteria": "Source evidence"},
            {"rank": 1, "requirement": "Python SQL", "proof_criteria": "Source evidence"},
            {"rank": 2, "requirement": "python sql", "proof_criteria": "Duplicate"},
        ]
    }

    normalized = normalize_requirements_payload(payload)

    assert normalized["requirements"] == [
        {"rank": 1, "requirement": "Python SQL", "proof_criteria": "Source evidence"},
        {"rank": 2, "requirement": "Build pipelines", "proof_criteria": "Source evidence"},
    ]


def test_normalize_customization_plan_payload_rejects_invalid_experience_edit() -> None:
    payload = {
        "focus_requirements": ["Python SQL"],
        "summary_changes": {"objective": "Prioritize data stack"},
        "experience_edits": [{"target": "latest_role"}],
    }

    with pytest.raises(ValidationError):
        normalize_customization_plan_payload(payload)
