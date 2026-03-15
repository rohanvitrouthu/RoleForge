from __future__ import annotations

from pathlib import Path

from pypdf import PdfReader, PdfWriter


def merge_pdf_packet(output_path: Path, *input_paths: Path) -> Path:
    writer = PdfWriter()
    for input_path in input_paths:
        if not input_path.exists():
            continue
        reader = PdfReader(str(input_path))
        for page in reader.pages:
            writer.add_page(page)

    if not writer.pages:
        raise ValueError("no input pdf pages available to merge")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("wb") as handle:
        writer.write(handle)
    return output_path
