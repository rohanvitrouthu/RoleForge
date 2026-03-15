from pathlib import Path

from app.services.storage.local import LocalFileStorage


def test_local_storage_writes_text(tmp_path: Path) -> None:
    storage = LocalFileStorage(str(tmp_path))
    out = storage.write_text("runs/2026/03/04/acme__role__id/outputs/resume.tex", "hello")
    assert Path(out).exists()
    assert Path(out).read_text(encoding="utf-8") == "hello"


def test_local_storage_blocks_traversal(tmp_path: Path) -> None:
    storage = LocalFileStorage(str(tmp_path))
    out = storage.write_text("../outside.txt", "x")
    assert str(tmp_path) in out
    assert "outside" in Path(out).name
