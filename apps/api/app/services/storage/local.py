import re
from pathlib import Path


class LocalFileStorage:
    def __init__(self, root: str) -> None:
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _safe_target(self, relative_path: str) -> Path:
        def sanitize_part(part: str) -> str:
            if part in {".", ".."}:
                return "blocked"
            cleaned = re.sub(r"[^a-zA-Z0-9._-]+", "_", part).strip("_")
            return cleaned or "unknown"

        parts = [sanitize_part(part) for part in relative_path.split("/") if part]
        target = self.root.joinpath(*parts)
        target.parent.mkdir(parents=True, exist_ok=True)
        if self.root not in target.parents and target != self.root:
            raise ValueError("invalid storage path")
        return target

    def write_text(self, relative_path: str, content: str) -> str:
        target = self._safe_target(relative_path)
        target.write_text(content, encoding="utf-8")
        return str(target)

    def write_bytes(self, relative_path: str, content: bytes) -> str:
        target = self._safe_target(relative_path)
        target.write_bytes(content)
        return str(target)

    def copy_file(self, source: Path, relative_path: str) -> str:
        target = self._safe_target(relative_path)
        target.write_bytes(source.read_bytes())
        return str(target)
