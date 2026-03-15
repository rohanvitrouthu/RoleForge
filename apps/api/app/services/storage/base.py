from pathlib import Path
from typing import Protocol


class StorageAdapter(Protocol):
    def write_text(self, relative_path: str, content: str) -> str:
        ...

    def write_bytes(self, relative_path: str, content: bytes) -> str:
        ...

    def copy_file(self, source: Path, relative_path: str) -> str:
        ...
