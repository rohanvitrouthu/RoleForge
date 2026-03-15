class GoogleDriveStorage:
    """TODO(Phase5): Implement Google Drive-backed storage adapter."""

    def write_text(self, relative_path: str, content: str) -> str:
        raise NotImplementedError("GoogleDriveStorage not implemented yet")

    def write_bytes(self, relative_path: str, content: bytes) -> str:
        raise NotImplementedError("GoogleDriveStorage not implemented yet")

    def copy_file(self, source, relative_path: str) -> str:
        raise NotImplementedError("GoogleDriveStorage not implemented yet")
