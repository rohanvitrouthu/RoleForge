from __future__ import annotations

import math
import re


_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _tokenize(text: str) -> list[str]:
    return _TOKEN_RE.findall(text.lower())


def _hash_token(token: str, dim: int) -> int:
    return sum((i + 1) * ord(ch) for i, ch in enumerate(token)) % dim


def embed_text(text: str, *, dim: int = 256) -> list[float]:
    """Deterministic, local embedding for development and tests."""
    if dim <= 0:
        raise ValueError("embedding dim must be > 0")

    vec = [0.0] * dim
    for token in _tokenize(text):
        vec[_hash_token(token, dim)] += 1.0

    norm = math.sqrt(sum(v * v for v in vec))
    if norm == 0.0:
        return vec
    return [v / norm for v in vec]
