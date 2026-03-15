from app.services.verify.verifier import verify_grounding


def _base_inputs() -> tuple[str, str]:
    base = """
    Acme Corp Senior Engineer 2022
    Built Python SQL Airflow ETL pipelines for analytics.
    """
    portfolio = """
    Portfolio Projects
    Fraud Detection Pipeline using Python SQL and Airflow.
    Customer Insights Dashboard project with ETL workflow.
    """
    return base, portfolio


def test_verifier_passes_grounded_content_with_warnings_allowed() -> None:
    base, portfolio = _base_inputs()
    markdown = """
    ## Experience
    - Built Python SQL Airflow ETL pipelines for analytics and reporting.
    """

    result = verify_grounding(
        base_resume_text=base,
        portfolio_text=portfolio,
        draft_text=markdown,
        customization_plan={
            "skills_reorder": ["Python", "SQL", "Airflow"],
            "experience_edits": [{"target": "latest_role", "instruction": "tighten bullet"}],
        },
        evidence_map={
            "req-1": {
                "snippets": ["Python SQL Airflow ETL pipelines", "analytics reporting"],
                "snippet_details": [
                    {"text": "Python SQL Airflow ETL pipelines", "score": 3, "document_name": "base_resume_a", "page_num": 1},
                    {"text": "Fraud Detection Pipeline using Python SQL and Airflow", "score": 2, "document_name": "portfolio_projects", "page_num": 1},
                ],
                "strength": "strong",
            }
        },
        target_role="Senior Engineer",
        company="Acme Corp",
    )

    assert result.passed is True
    assert result.gating_decision == "pass"
    assert 0.0 <= result.confidence_score <= 1.0


def test_verifier_fails_unsupported_skill() -> None:
    base, portfolio = _base_inputs()
    markdown = "- Built Kubernetes platform"

    result = verify_grounding(
        base_resume_text=base,
        portfolio_text=portfolio,
        draft_text=markdown,
        customization_plan={"skills_reorder": ["Kubernetes"], "experience_edits": []},
        evidence_map={"req-1": {"snippets": ["Python SQL"], "snippet_details": [{"text": "Python SQL", "score": 2, "document_name": "base_resume_a", "page_num": 1}], "strength": "weak"}},
        target_role="Senior Engineer",
        company="Acme Corp",
    )

    assert result.passed is False
    assert any(v["code"] == "UNSUPPORTED_SKILL" for v in result.violations)


def test_verifier_fails_unsupported_entity_title() -> None:
    base, portfolio = _base_inputs()
    markdown = "- Principal Architect at MegaCorp Inc"

    result = verify_grounding(
        base_resume_text=base,
        portfolio_text=portfolio,
        draft_text=markdown,
        customization_plan={"skills_reorder": ["Python"], "experience_edits": []},
        evidence_map={"req-1": {"snippets": ["Python"], "snippet_details": [{"text": "Python", "score": 2, "document_name": "base_resume_a", "page_num": 1}], "strength": "weak"}},
        target_role="Senior Engineer",
        company="Acme Corp",
    )

    assert result.gating_decision == "needs_review"
    assert any(v["code"] == "UNKNOWN_ENTITY" for v in result.violations)


def test_verifier_fails_invented_date() -> None:
    base, portfolio = _base_inputs()
    markdown = "- Led team in 2025 for migration"

    result = verify_grounding(
        base_resume_text=base,
        portfolio_text=portfolio,
        draft_text=markdown,
        customization_plan={"skills_reorder": ["Python"], "experience_edits": []},
        evidence_map={"req-1": {"snippets": ["migration"], "snippet_details": [{"text": "migration", "score": 2, "document_name": "base_resume_a", "page_num": 1}], "strength": "weak"}},
        target_role="Senior Engineer",
        company="Acme Corp",
    )

    assert result.passed is False
    assert any(v["code"] == "DATE_MISMATCH" for v in result.violations)


def test_verifier_fails_changed_bullet_without_evidence_link() -> None:
    base, portfolio = _base_inputs()
    markdown = "- Delivered new recommendation engine with Go and Rust"

    result = verify_grounding(
        base_resume_text=base,
        portfolio_text=portfolio,
        draft_text=markdown,
        customization_plan={"skills_reorder": ["Python"], "experience_edits": [{"target": "latest_role"}]},
        evidence_map={"req-1": {"snippets": ["Python SQL"], "snippet_details": [{"text": "Python SQL", "score": 2, "document_name": "base_resume_a", "page_num": 1}], "strength": "weak"}},
        target_role="Senior Engineer",
        company="Acme Corp",
    )

    assert result.gating_decision == "needs_review"
    assert any(v["code"] == "MISSING_EVIDENCE_LINK" for v in result.violations)


def test_verifier_warning_only_case_still_passes() -> None:
    base, portfolio = _base_inputs()
    markdown = """
    - Built Python SQL Airflow ETL pipelines for analytics.
    - Delivered dashboard insights with ETL workflows.
    """

    result = verify_grounding(
        base_resume_text=base,
        portfolio_text=portfolio,
        draft_text=markdown,
        customization_plan={"skills_reorder": ["Python", "SQL"], "experience_edits": []},
        evidence_map={
            "req-1": {
                "snippets": ["Python SQL Airflow dashboard insights ETL workflow"],
                "snippet_details": [
                    {
                        "text": "Python SQL Airflow dashboard insights ETL workflow",
                        "score": 2,
                        "document_name": "portfolio_projects",
                        "page_num": 1,
                    },
                ],
                "strength": "weak",
            }
        },
        target_role="Senior Engineer",
        company="Acme Corp",
    )

    assert result.gating_decision == "pass"
    assert any(v["code"] == "LOW_EVIDENCE_DENSITY" for v in result.violations)
