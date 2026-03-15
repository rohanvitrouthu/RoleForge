from __future__ import annotations

from dataclasses import dataclass
import re


@dataclass
class MarkdownStructureResult:
    passed: bool
    gating_decision: str
    reasons: list[str]
    details: dict


def _heading_lines(markdown_text: str) -> list[str]:
    return [line.strip() for line in markdown_text.splitlines() if line.strip().startswith("#")]


def _bullet_lines(markdown_text: str) -> list[str]:
    return [line.strip() for line in markdown_text.splitlines() if line.strip().startswith(("- ", "* "))]


def _paragraphs(markdown_text: str) -> list[str]:
    paragraphs = [part.strip() for part in re.split(r"\n\s*\n", markdown_text) if part.strip()]
    return [item for item in paragraphs if not item.startswith("#") and not item.startswith(("- ", "* "))]


def validate_resume_markdown(markdown_text: str) -> MarkdownStructureResult:
    headings = _heading_lines(markdown_text)
    bullets = _bullet_lines(markdown_text)
    reasons: list[str] = []

    if len(markdown_text.strip()) < 120:
        reasons.append("resume_markdown_too_short")
    if len(headings) < 2:
        reasons.append("resume_requires_at_least_two_headings")
    if len(bullets) < 3:
        reasons.append("resume_requires_at_least_three_bullets")

    return MarkdownStructureResult(
        passed=not reasons,
        gating_decision="pass" if not reasons else "needs_review",
        reasons=reasons,
        details={
            "content_chars": len(markdown_text.strip()),
            "heading_count": len(headings),
            "bullet_count": len(bullets),
        },
    )


def validate_cover_letter_markdown(markdown_text: str) -> MarkdownStructureResult:
    paragraphs = _paragraphs(markdown_text)
    reasons: list[str] = []

    if len(markdown_text.strip()) < 120:
        reasons.append("cover_letter_markdown_too_short")
    if len(paragraphs) < 2:
        reasons.append("cover_letter_requires_multiple_paragraphs")

    return MarkdownStructureResult(
        passed=not reasons,
        gating_decision="pass" if not reasons else "needs_review",
        reasons=reasons,
        details={
            "content_chars": len(markdown_text.strip()),
            "paragraph_count": len(paragraphs),
        },
    )
