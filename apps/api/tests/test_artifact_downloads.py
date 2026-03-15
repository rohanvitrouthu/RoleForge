from pathlib import Path

import pytest

from app.services.storage.path_resolver import resolve_local_artifact_path


def test_resolve_local_artifact_path_allows_in_root(tmp_path: Path) -> None:
    path = resolve_local_artifact_path(str(tmp_path), str(tmp_path / "runs" / "a.txt"))
    assert str(path).startswith(str(tmp_path))


def test_resolve_local_artifact_path_blocks_outside(tmp_path: Path) -> None:
    outside = tmp_path.parent / "outside.txt"
    with pytest.raises(ValueError):
        resolve_local_artifact_path(str(tmp_path), str(outside))
