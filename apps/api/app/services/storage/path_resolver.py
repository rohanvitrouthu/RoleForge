from __future__ import annotations

from pathlib import Path


def resolve_local_artifact_path(artifacts_root: str, storage_uri: str) -> Path:
    root = Path(artifacts_root).resolve()
    candidate = Path(storage_uri)
    if not candidate.is_absolute():
        candidate = root / candidate
    candidate = candidate.resolve()

    if candidate != root and root not in candidate.parents:
        raise ValueError("artifact path is outside artifacts root")
    return candidate
