from __future__ import annotations

from pathlib import Path

from app.services.compiler.markdown_pdf import MarkdownPdfRenderer
from app.services.verify.ats import extract_pdf_text


def test_markdown_pdf_renderer_creates_extractable_pdf(tmp_path: Path) -> None:
    markdown_path = tmp_path / "resume.md"
    markdown_path.write_text(
        "# Tailored Resume\n\n## Experience\n- Built Python SQL Airflow pipelines.\n- Improved reliability for analytics workloads.\n",
        encoding="utf-8",
    )

    rendered = MarkdownPdfRenderer().render(markdown_path)

    assert rendered.pdf_path.exists()
    extracted = extract_pdf_text(rendered.pdf_path)
    assert "Tailored Resume" in extracted
    assert "Python SQL Airflow" in extracted
