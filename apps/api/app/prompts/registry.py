from __future__ import annotations

from functools import lru_cache
from pathlib import Path


PROMPTS_DIR = Path(__file__).resolve().parent / "templates"


@lru_cache(maxsize=32)
def load_prompt(version: str) -> str:
    prompt_path = PROMPTS_DIR / f"{version}.txt"
    if not prompt_path.exists():
        raise FileNotFoundError(f"prompt version not found: {version}")
    return prompt_path.read_text(encoding="utf-8").strip()
