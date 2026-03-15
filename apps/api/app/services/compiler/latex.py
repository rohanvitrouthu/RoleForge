from __future__ import annotations

import subprocess
from pathlib import Path

from app.core.config import get_settings


class LatexCompiler:
    def _local_cmd(self, tex_name: str) -> list[str]:
        return [
            "pdflatex",
            "-interaction=nonstopmode",
            "-halt-on-error",
            "-file-line-error",
            tex_name,
        ]

    def _docker_cmd(self, tex_name: str, run_dir: Path) -> list[str]:
        settings = get_settings()
        return [
            "docker",
            "run",
            "--rm",
            "--network",
            "none",
            "--cpus",
            settings.tex_compile_docker_cpus,
            "--memory",
            settings.tex_compile_docker_memory,
            "--pids-limit",
            str(settings.tex_compile_docker_pids_limit),
            "-w",
            "/work",
            "-v",
            f"{run_dir}:/work",
            settings.tex_compile_docker_image,
            "pdflatex",
            "-interaction=nonstopmode",
            "-halt-on-error",
            "-file-line-error",
            tex_name,
        ]

    def compile_tex(self, tex_path: Path) -> tuple[Path | None, str]:
        settings = get_settings()
        run_dir = tex_path.parent
        backend = settings.tex_compile_backend.lower().strip()
        cmd = self._docker_cmd(tex_path.name, run_dir) if backend == "docker" else self._local_cmd(tex_path.name)
        try:
            proc = subprocess.run(cmd, cwd=run_dir, capture_output=True, text=True, timeout=settings.tex_compile_timeout_sec, check=False)
            logs = (
                f"BACKEND: {backend}\n"
                f"CMD: {' '.join(cmd)}\n"
                f"RETURN_CODE: {proc.returncode}\n"
                f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
            )
            pdf_path = run_dir / (tex_path.stem + ".pdf")
            if proc.returncode == 0 and pdf_path.exists():
                return pdf_path, logs
            return None, logs
        except Exception as exc:  # noqa: BLE001
            return None, f"BACKEND: {backend}\nCompiler exception: {exc}"
