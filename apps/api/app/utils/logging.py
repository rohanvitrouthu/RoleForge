import json
import logging


def configure_logging(level: str = "INFO") -> None:
    logging.basicConfig(level=getattr(logging, level.upper(), logging.INFO), format="%(message)s")


class JsonLogger:
    def __init__(self, name: str) -> None:
        self._logger = logging.getLogger(name)

    def info(self, message: str, **fields: object) -> None:
        payload = {"level": "info", "message": message, **fields}
        self._logger.info(json.dumps(payload, default=str))

    def error(self, message: str, **fields: object) -> None:
        payload = {"level": "error", "message": message, **fields}
        self._logger.error(json.dumps(payload, default=str))
