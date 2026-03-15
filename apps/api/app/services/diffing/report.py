from __future__ import annotations

import difflib
import re


def _extract_sections_markdown(text: str) -> dict[str, str]:
    sections: dict[str, str] = {}
    matches = list(re.finditer(r"^(#{1,3})\s+(.+)$", text, flags=re.MULTILINE))
    if not matches:
        return {"document": text}

    for idx, match in enumerate(matches):
        section_name = match.group(2).strip()
        start = match.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(text)
        sections[section_name] = text[start:end].strip()
    return sections


def _extract_sections_plain(text: str) -> dict[str, str]:
    lines = [line.strip() for line in text.splitlines()]
    sections: dict[str, str] = {}
    current = "document"
    buf: list[str] = []

    for line in lines:
        if not line:
            continue
        is_heading = line.isupper() or (line.endswith(":") and len(line.split()) <= 6)
        if is_heading:
            sections[current] = "\n".join(buf).strip()
            current = line.rstrip(":")
            buf = []
        else:
            buf.append(line)
    sections[current] = "\n".join(buf).strip()
    return {k: v for k, v in sections.items() if v}


def build_diff_report(base_text: str, draft_text: str, changed_bullets: list[dict]) -> dict:
    base_lines = base_text.splitlines()
    draft_lines = draft_text.splitlines()
    unified = list(difflib.unified_diff(base_lines, draft_lines, fromfile="base_resume", tofile="tailored_resume", n=2))

    base_sections = _extract_sections_plain(base_text)
    draft_sections = _extract_sections_markdown(draft_text)
    section_names = sorted(set(base_sections.keys()) | set(draft_sections.keys()))

    section_diffs: list[dict] = []
    for name in section_names:
        before = base_sections.get(name, "")
        after = draft_sections.get(name, "")
        if before == after:
            continue
        lines = list(difflib.unified_diff(before.splitlines(), after.splitlines(), fromfile=f"{name}:before", tofile=f"{name}:after", n=1))
        if lines:
            section_diffs.append({"section": name, "diff_lines": lines[:120]})

    return {
        "unified_diff": unified[:300],
        "section_diffs": section_diffs,
        "changed_bullets": changed_bullets,
    }
