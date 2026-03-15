from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader

from app.core.config import get_settings


@dataclass
class ATSCheckResult:
    passed: bool
    score: float
    reasons: list[str]
    output_chars: int
    output_words: int
    keyword_coverage: float
    matched_keywords: list[str]
    missing_keywords: list[str]


def _normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def _content_keywords(content: str) -> list[str]:
    raw = re.sub(r"[#>*_`[\](){}/\\|-]+", " ", content)
    tokens = [t for t in re.findall(r"[a-zA-Z0-9][a-zA-Z0-9+.#-]{2,}", raw.lower())]
    stop = {"resume", "summary", "experience", "skills", "projects", "cover", "letter"}
    unique: list[str] = []
    seen: set[str] = set()
    for tok in tokens:
        if tok in stop or tok in seen:
            continue
        seen.add(tok)
        unique.append(tok)
    return unique[:80]


def extract_pdf_text(pdf_path: Path) -> str:
    reader = PdfReader(str(pdf_path))
    pages = [(p.extract_text() or "") for p in reader.pages]
    return "\n".join(pages)


def check_ats_roundtrip(pdf_path: Path, draft_text: str) -> ATSCheckResult:
    settings = get_settings()
    pdf_text = _normalize_text(extract_pdf_text(pdf_path))
    output_chars = len(pdf_text)
    output_words = len(pdf_text.split())

    keywords = _content_keywords(draft_text)
    matched = [kw for kw in keywords if kw in pdf_text]
    missing = [kw for kw in keywords if kw not in pdf_text]
    keyword_coverage = (len(matched) / len(keywords)) if keywords else 0.0

    reasons: list[str] = []
    if output_chars < settings.ats_min_output_chars:
        reasons.append(f"pdf_text_too_short_chars<{settings.ats_min_output_chars}")
    if output_words < settings.ats_min_word_count:
        reasons.append(f"pdf_text_too_short_words<{settings.ats_min_word_count}")
    if keyword_coverage < settings.ats_min_keyword_coverage:
        reasons.append(f"keyword_coverage_below_threshold<{settings.ats_min_keyword_coverage}")

    score = min(
        1.0,
        (output_chars / max(settings.ats_min_output_chars, 1)) * 0.25
        + (output_words / max(settings.ats_min_word_count, 1)) * 0.25
        + (keyword_coverage * 0.5),
    )
    return ATSCheckResult(
        passed=not reasons,
        score=round(score, 4),
        reasons=reasons,
        output_chars=output_chars,
        output_words=output_words,
        keyword_coverage=round(keyword_coverage, 4),
        matched_keywords=matched[:40],
        missing_keywords=missing[:40],
    )
