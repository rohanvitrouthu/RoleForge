from __future__ import annotations

from pathlib import Path

from app.core.config import get_settings
from app.services.verify.ats import check_ats_roundtrip


def test_ats_check_passes_with_sufficient_roundtrip(monkeypatch, tmp_path: Path) -> None:
    pdf_path = tmp_path / "resume.pdf"
    pdf_path.write_bytes(b"%PDF-1.4")
    markdown = """
    ## Experience
    - Built Python SQL Airflow ETL pipelines for analytics and reporting.
    - Improved data platform reliability and team delivery quality.
    """

    monkeypatch.setenv("ATS_MIN_OUTPUT_CHARS", "20")
    monkeypatch.setenv("ATS_MIN_WORD_COUNT", "5")
    monkeypatch.setenv("ATS_MIN_KEYWORD_COVERAGE", "0.2")
    get_settings.cache_clear()
    monkeypatch.setattr(
        "app.services.verify.ats.extract_pdf_text",
        lambda _: "Built Python SQL Airflow ETL pipelines for analytics and reporting with reliability gains.",
    )

    result = check_ats_roundtrip(pdf_path, markdown)
    assert result.passed is True
    assert result.keyword_coverage >= 0.2
    assert result.output_words >= 5

    get_settings.cache_clear()


def test_ats_check_fails_with_short_or_unmatched_output(monkeypatch, tmp_path: Path) -> None:
    pdf_path = tmp_path / "resume.pdf"
    pdf_path.write_bytes(b"%PDF-1.4")
    markdown = "- Built Python SQL Airflow ETL pipelines for analytics."

    monkeypatch.setenv("ATS_MIN_OUTPUT_CHARS", "60")
    monkeypatch.setenv("ATS_MIN_WORD_COUNT", "10")
    monkeypatch.setenv("ATS_MIN_KEYWORD_COVERAGE", "0.8")
    get_settings.cache_clear()
    monkeypatch.setattr("app.services.verify.ats.extract_pdf_text", lambda _: "short text")

    result = check_ats_roundtrip(pdf_path, markdown)
    assert result.passed is False
    assert result.reasons
    assert result.score < 1.0

    get_settings.cache_clear()
