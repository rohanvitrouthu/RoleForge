from __future__ import annotations

from dataclasses import dataclass
import re


@dataclass
class VerifierViolation:
    code: str
    severity: str
    message: str
    offending_text: str | None = None
    requirement_id: str | None = None


@dataclass
class VerifierResult:
    passed: bool
    gating_decision: str
    reasons: list[str]
    offending_lines: list[str]
    evidence_coverage: dict
    violations: list[dict]
    confidence_score: float
    changed_bullets: list[dict]


def _normalize_text(text: str) -> str:
    normalized = re.sub(r"[^a-z0-9]+", " ", text.lower())
    return re.sub(r"\s+", " ", normalized).strip()


def extract_bullets(text: str) -> list[str]:
    bullets: list[str] = []

    for match in re.findall(r"\\item\s+([^\\\n]+)", text):
        candidate = match.strip()
        if len(candidate.split()) >= 4:
            bullets.append(candidate)

    for line in text.splitlines():
        candidate = line.strip()
        if candidate.startswith(("- ", "* ", "• ")):
            candidate = candidate[2:].strip()
        if len(candidate.split()) >= 6 and not candidate.startswith("\\"):
            bullets.append(candidate)

    deduped: list[str] = []
    seen: set[str] = set()
    for item in bullets:
        key = _normalize_text(item)
        if key and key not in seen:
            seen.add(key)
            deduped.append(item)
    return deduped


def _token_set(text: str) -> set[str]:
    return {t for t in _normalize_text(text).split() if len(t) > 2}


def _token_overlap_ratio(a: str, b: str) -> float:
    a_tokens = _token_set(a)
    b_tokens = _token_set(b)
    if not a_tokens:
        return 0.0
    return len(a_tokens & b_tokens) / len(a_tokens)


def _is_project_like(text: str) -> bool:
    project_tokens = {"project", "platform", "pipeline", "dashboard", "application", "app", "etl"}
    return bool(_token_set(text) & project_tokens)


def _looks_like_employer_or_title(phrase: str) -> bool:
    phrase_l = phrase.lower()
    markers = {
        "inc",
        "llc",
        "corp",
        "company",
        "technologies",
        "systems",
        "engineer",
        "developer",
        "architect",
        "manager",
        "scientist",
        "lead",
        "principal",
        "senior",
    }
    return any(marker in phrase_l for marker in markers)


def verify_grounding(
    base_resume_text: str,
    portfolio_text: str,
    draft_text: str,
    diff_plan: dict,
    evidence_map: dict,
    target_role: str,
    company: str,
) -> VerifierResult:
    violations: list[VerifierViolation] = []

    source_text = f"{base_resume_text}\n{portfolio_text}"
    source_text_l = source_text.lower()
    draft_text_l = draft_text.lower()

    # Hard guard for explicit invention markers.
    if "invent" in draft_text_l:
        violations.append(
            VerifierViolation(
                code="INVENTION_MARKER",
                severity="error",
                message="Draft contains explicit invention marker text",
                offending_text="invent",
            )
        )

    # Skill consistency check using source vocabulary.
    known_skills = _token_set(source_text)
    for skill in diff_plan.get("skills_reorder", []):
        if _normalize_text(skill) not in known_skills:
            violations.append(
                VerifierViolation(
                    code="UNSUPPORTED_SKILL",
                    severity="error",
                    message=f"Skill not found in source PDFs: {skill}",
                    offending_text=skill,
                )
            )

    # Date consistency checks.
    source_years = set(re.findall(r"\b(?:19|20)\d{2}\b", source_text))
    draft_years = set(re.findall(r"\b(?:19|20)\d{2}\b", draft_text))
    for year in sorted(draft_years - source_years):
        violations.append(
            VerifierViolation(
                code="DATE_MISMATCH",
                severity="error",
                message=f"Draft includes year not present in source PDFs: {year}",
                offending_text=year,
            )
        )

    # Entity consistency checks.
    phrase_pattern = re.compile(r"\b[A-Z][A-Za-z0-9&.+-]*(?:\s+[A-Z][A-Za-z0-9&.+-]*){0,3}\b")
    source_phrases = {p.strip() for p in phrase_pattern.findall(source_text)}
    allowed_phrases = source_phrases | {target_role.strip(), company.strip()} | {"LaTeX", "ATS"}
    draft_phrases = {p.strip() for p in phrase_pattern.findall(draft_text)}

    unknown_employer_title_phrases: list[str] = []
    unknown_other_phrases: list[str] = []
    for phrase in sorted(draft_phrases):
        if not phrase or phrase in allowed_phrases:
            continue
        if _looks_like_employer_or_title(phrase):
            unknown_employer_title_phrases.append(phrase)
        else:
            unknown_other_phrases.append(phrase)

    for phrase in unknown_employer_title_phrases:
        violations.append(
            VerifierViolation(
                code="UNKNOWN_ENTITY",
                severity="error",
                message=f"Potential employer/title not grounded in source PDFs: {phrase}",
                offending_text=phrase,
            )
        )

    if len(unknown_other_phrases) > 6:
        violations.append(
            VerifierViolation(
                code="CAPITALIZATION_CLUSTER",
                severity="warning",
                message="Draft contains many unsupported title-cased phrases",
                offending_text=", ".join(unknown_other_phrases[:6]),
            )
        )

    # Evidence coverage and density checks.
    evidence_coverage: dict[str, dict] = {}
    for req_id, evidence in evidence_map.items():
        snippets = evidence.get("snippets", [])
        snippet_details = evidence.get("snippet_details", [])
        evidence_coverage[req_id] = {
            "snippet_count": len(snippets),
            "detail_count": len(snippet_details),
            "strength": evidence.get("strength", "unknown"),
        }

        if not snippets:
            violations.append(
                VerifierViolation(
                    code="MISSING_EVIDENCE",
                    severity="error",
                    message=f"Missing evidence snippets for requirement {req_id}",
                    requirement_id=req_id,
                )
            )
        elif len(snippets) < 2:
            violations.append(
                VerifierViolation(
                    code="LOW_EVIDENCE_DENSITY",
                    severity="warning",
                    message=f"Low evidence density for requirement {req_id}",
                    requirement_id=req_id,
                )
            )

    # Changed-bullet detection and evidence linking.
    base_bullets = extract_bullets(base_resume_text)
    draft_bullets = extract_bullets(draft_text)
    base_norm = {_normalize_text(b) for b in base_bullets}

    changed_bullets: list[dict] = []
    for bullet in draft_bullets:
        bullet_norm = _normalize_text(bullet)
        if not bullet_norm or bullet_norm in base_norm:
            continue

        matched_requirements: list[str] = []
        matched_snippets: list[dict] = []
        for req_id, evidence in evidence_map.items():
            snippet_details = evidence.get("snippet_details", [])
            for detail in snippet_details:
                snippet_text = detail.get("text", "")
                overlap = _token_overlap_ratio(bullet, snippet_text)
                if overlap >= 0.2:
                    matched_requirements.append(req_id)
                    matched_snippets.append(
                        {
                            "requirement_id": req_id,
                            "document_name": detail.get("document_name"),
                            "score": detail.get("score", 0),
                            "overlap": round(overlap, 4),
                        }
                    )

        matched_requirements = sorted(set(matched_requirements))
        changed_entry = {
            "bullet": bullet,
            "matched_requirements": matched_requirements,
            "matched_snippets": matched_snippets,
        }
        changed_bullets.append(changed_entry)

        if not matched_requirements:
            violations.append(
                VerifierViolation(
                    code="MISSING_EVIDENCE_LINK",
                    severity="error",
                    message="Changed bullet lacks evidence linkage",
                    offending_text=bullet,
                )
            )
        else:
            best_quality = 0.0
            for detail in matched_snippets:
                if detail["score"] is None:
                    continue
                quality = float(detail["score"])
                if quality > best_quality:
                    best_quality = quality
            if len(bullet) > 30 and best_quality < 1.0:
                violations.append(
                    VerifierViolation(
                        code="LOW_QUALITY_EVIDENCE",
                        severity="error",
                        message="Changed bullet linked only to low-quality evidence",
                        offending_text=bullet,
                    )
                )

            if _is_project_like(bullet):
                has_portfolio_match = any(detail.get("document_name") == "portfolio_projects" for detail in matched_snippets)
                if not has_portfolio_match:
                    violations.append(
                        VerifierViolation(
                            code="PROJECT_NOT_FROM_PORTFOLIO",
                            severity="error",
                            message="Project-like bullet is not grounded in portfolio_projects evidence",
                            offending_text=bullet,
                        )
                    )

    error_count = sum(1 for v in violations if v.severity == "error")
    warning_count = sum(1 for v in violations if v.severity == "warning")
    confidence_score = max(0.0, min(1.0, 1.0 - (error_count * 0.2) - (warning_count * 0.05)))
    gating_decision = "needs_review" if error_count > 0 else "pass"

    reasons = [v.message for v in violations]
    offending_lines = [v.offending_text for v in violations if v.offending_text]

    return VerifierResult(
        passed=gating_decision == "pass",
        gating_decision=gating_decision,
        reasons=reasons,
        offending_lines=offending_lines,
        evidence_coverage=evidence_coverage,
        violations=[v.__dict__ for v in violations],
        confidence_score=confidence_score,
        changed_bullets=changed_bullets,
    )
