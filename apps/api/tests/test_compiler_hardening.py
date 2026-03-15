from __future__ import annotations

import types
from pathlib import Path

from app.core.config import get_settings
from app.services.compiler.latex import LatexCompiler


def test_latex_compiler_uses_hardened_local_flags(monkeypatch, tmp_path: Path) -> None:
    tex = tmp_path / "resume.tex"
    tex.write_text("\\documentclass{article}\\begin{document}x\\end{document}", encoding="utf-8")
    pdf = tmp_path / "resume.pdf"
    pdf.write_bytes(b"%PDF-1.4")

    calls = {}

    def _fake_run(cmd, cwd, capture_output, text, timeout, check):
        calls["cmd"] = cmd
        calls["timeout"] = timeout
        return types.SimpleNamespace(returncode=0, stdout="ok", stderr="")

    monkeypatch.setenv("TEX_COMPILE_BACKEND", "local")
    monkeypatch.setenv("TEX_COMPILE_TIMEOUT_SEC", "33")
    get_settings.cache_clear()
    monkeypatch.setattr("app.services.compiler.latex.subprocess.run", _fake_run)

    out_pdf, logs = LatexCompiler().compile_tex(tex)
    assert out_pdf == pdf
    assert "-halt-on-error" in calls["cmd"]
    assert "-file-line-error" in calls["cmd"]
    assert calls["timeout"] == 33
    assert "BACKEND: local" in logs

    get_settings.cache_clear()


def test_latex_compiler_builds_docker_command(monkeypatch, tmp_path: Path) -> None:
    tex = tmp_path / "resume.tex"
    tex.write_text("\\documentclass{article}\\begin{document}x\\end{document}", encoding="utf-8")
    pdf = tmp_path / "resume.pdf"
    pdf.write_bytes(b"%PDF-1.4")

    calls = {}

    def _fake_run(cmd, cwd, capture_output, text, timeout, check):
        calls["cmd"] = cmd
        return types.SimpleNamespace(returncode=0, stdout="ok", stderr="")

    monkeypatch.setenv("TEX_COMPILE_BACKEND", "docker")
    monkeypatch.setenv("TEX_COMPILE_DOCKER_IMAGE", "tex:test")
    get_settings.cache_clear()
    monkeypatch.setattr("app.services.compiler.latex.subprocess.run", _fake_run)

    out_pdf, _ = LatexCompiler().compile_tex(tex)
    assert out_pdf == pdf
    assert calls["cmd"][0:3] == ["docker", "run", "--rm"]
    assert "--network" in calls["cmd"]
    assert "none" in calls["cmd"]
    assert "tex:test" in calls["cmd"]
    assert "pdflatex" in calls["cmd"]

    get_settings.cache_clear()
