from __future__ import annotations

import textwrap
from dataclasses import dataclass
from pathlib import Path


@dataclass
class RenderedPdf:
    pdf_path: Path
    logs: str


class MarkdownPdfRenderer:
    page_width = 612
    page_height = 792
    left_margin = 54
    top_margin = 54
    bottom_margin = 54
    line_height = 16
    max_chars = 88

    def _escape_pdf_text(self, text: str) -> str:
        return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    def _markdown_to_lines(self, markdown_text: str) -> list[str]:
        lines: list[str] = []
        for raw_line in markdown_text.splitlines():
            line = raw_line.rstrip()
            stripped = line.strip()
            if not stripped:
                lines.append("")
                continue

            prefix = ""
            body = stripped
            if stripped.startswith("# "):
                prefix = ""
                body = stripped[2:]
            elif stripped.startswith("## "):
                prefix = ""
                body = stripped[3:]
            elif stripped.startswith("### "):
                prefix = ""
                body = stripped[4:]
            elif stripped.startswith(("- ", "* ")):
                prefix = u"\u2022 "
                body = stripped[2:]

            wrapped = textwrap.wrap(body, width=self.max_chars - len(prefix)) or [body]
            for idx, part in enumerate(wrapped):
                lines.append(f"{prefix if idx == 0 else '  '}{part}")
        return lines

    def _build_pdf(self, lines: list[str]) -> bytes:
        pages: list[list[str]] = []
        usable_height = self.page_height - self.top_margin - self.bottom_margin
        lines_per_page = max(1, usable_height // self.line_height)
        for start in range(0, max(len(lines), 1), lines_per_page):
            chunk = lines[start : start + lines_per_page]
            pages.append(chunk or [""])

        objects: list[bytes] = []

        def add_object(content: str | bytes) -> int:
            if isinstance(content, str):
                data = content.encode("latin-1")
            else:
                data = content
            objects.append(data)
            return len(objects)

        font_id = add_object("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
        page_ids: list[int] = []
        content_ids: list[int] = []

        pages_id_placeholder = add_object("<<>>")

        for page_lines in pages:
            y = self.page_height - self.top_margin
            content_parts = ["BT", "/F1 11 Tf"]
            for line in page_lines:
                escaped = self._escape_pdf_text(line)
                content_parts.append(f"1 0 0 1 {self.left_margin} {y} Tm ({escaped}) Tj")
                y -= self.line_height
            content_parts.append("ET")
            stream = "\n".join(content_parts).encode("latin-1", errors="replace")
            content_id = add_object(b"<< /Length " + str(len(stream)).encode("ascii") + b" >>\nstream\n" + stream + b"\nendstream")
            content_ids.append(content_id)
            page_id = add_object(
                f"<< /Type /Page /Parent {pages_id_placeholder} 0 R /MediaBox [0 0 {self.page_width} {self.page_height}] "
                f"/Resources << /Font << /F1 {font_id} 0 R >> >> /Contents {content_id} 0 R >>"
            )
            page_ids.append(page_id)

        pages_kids = " ".join(f"{page_id} 0 R" for page_id in page_ids)
        objects[pages_id_placeholder - 1] = (
            f"<< /Type /Pages /Kids [{pages_kids}] /Count {len(page_ids)} >>".encode("latin-1")
        )
        catalog_id = add_object(f"<< /Type /Catalog /Pages {pages_id_placeholder} 0 R >>")

        output = bytearray(b"%PDF-1.4\n")
        offsets = [0]
        for idx, obj in enumerate(objects, start=1):
            offsets.append(len(output))
            output.extend(f"{idx} 0 obj\n".encode("latin-1"))
            output.extend(obj)
            output.extend(b"\nendobj\n")

        xref_offset = len(output)
        output.extend(f"xref\n0 {len(objects) + 1}\n".encode("latin-1"))
        output.extend(b"0000000000 65535 f \n")
        for offset in offsets[1:]:
            output.extend(f"{offset:010d} 00000 n \n".encode("latin-1"))
        output.extend(
            f"trailer\n<< /Size {len(objects) + 1} /Root {catalog_id} 0 R >>\nstartxref\n{xref_offset}\n%%EOF\n".encode("latin-1")
        )
        return bytes(output)

    def render(self, markdown_path: Path) -> RenderedPdf:
        markdown_text = markdown_path.read_text(encoding="utf-8")
        lines = self._markdown_to_lines(markdown_text)
        pdf_bytes = self._build_pdf(lines)
        pdf_path = markdown_path.with_suffix(".pdf")
        pdf_path.write_bytes(pdf_bytes)
        return RenderedPdf(pdf_path=pdf_path, logs=f"BACKEND: builtin\nSOURCE: {markdown_path}\nPAGES_RENDERED: {max(1, len(lines))}")
