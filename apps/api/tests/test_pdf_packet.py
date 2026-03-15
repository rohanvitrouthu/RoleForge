from __future__ import annotations

from pathlib import Path

from pypdf import PdfReader

from app.services.compiler.markdown_pdf import MarkdownPdfRenderer
from app.services.compiler.pdf_packet import merge_pdf_packet


def test_merge_pdf_packet_combines_multiple_documents(tmp_path: Path) -> None:
    renderer = MarkdownPdfRenderer()
    cover_path = tmp_path / "cover_letter.md"
    resume_path = tmp_path / "resume.md"
    cover_path.write_text("# Cover Letter\n\nFirst document.\n", encoding="utf-8")
    resume_path.write_text("# Resume\n\nSecond document.\n", encoding="utf-8")

    cover_pdf = renderer.render(cover_path).pdf_path
    resume_pdf = renderer.render(resume_path).pdf_path
    packet_pdf = merge_pdf_packet(tmp_path / "application_packet.pdf", cover_pdf, resume_pdf)

    reader = PdfReader(str(packet_pdf))
    assert len(reader.pages) == 2
