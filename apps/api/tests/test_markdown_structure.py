from __future__ import annotations

from app.services.verify.markdown_structure import validate_cover_letter_markdown, validate_resume_markdown


def test_validate_resume_markdown_passes_for_expected_shape() -> None:
    markdown = """
    # Tailored Resume

    ## Summary
    - Python
    - SQL
    - Airflow

    ## Experience
    - Built analytics pipelines for stakeholder reporting.
    - Improved orchestration reliability across ETL jobs.
    """

    result = validate_resume_markdown(markdown)

    assert result.passed is True
    assert result.gating_decision == "pass"


def test_validate_cover_letter_markdown_requires_multiple_paragraphs() -> None:
    markdown = "Thanks for reviewing my application."

    result = validate_cover_letter_markdown(markdown)

    assert result.passed is False
    assert "cover_letter_requires_multiple_paragraphs" in result.reasons
