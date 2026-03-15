from app.core.config import get_settings
from app.services.storage.local import LocalFileStorage


def get_storage_adapter() -> LocalFileStorage:
    settings = get_settings()
    return LocalFileStorage(settings.artifacts_root)
