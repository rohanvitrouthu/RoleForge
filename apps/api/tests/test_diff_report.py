from app.services.diffing.report import build_diff_report


def test_build_diff_report_contains_unified_and_sections() -> None:
    base = """EXPERIENCE\nBuilt data pipelines\n"""
    draft = """\\section*{Experience}\n\\item Built modern data pipelines with Python\n"""
    changed_bullets = [{"bullet": "Built modern data pipelines with Python", "matched_requirements": ["req-1"]}]

    report = build_diff_report(base, draft, changed_bullets)

    assert "unified_diff" in report
    assert "section_diffs" in report
    assert report["changed_bullets"] == changed_bullets
    assert isinstance(report["unified_diff"], list)
