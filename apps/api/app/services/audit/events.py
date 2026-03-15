from __future__ import annotations

from datetime import UTC, datetime


class EventNormalizer:
    def __init__(self) -> None:
        self._seq: dict[str, int] = {}

    def next_payload(
        self,
        run_id: str,
        event_type: str,
        payload: dict,
        *,
        category: str = "pipeline",
        node: str | None = None,
        status: str | None = None,
    ) -> dict:
        seq = self._seq.get(run_id, 0) + 1
        self._seq[run_id] = seq
        return {
            "schema_version": "v2",
            "correlation_id": run_id,
            "sequence": seq,
            "timestamp": datetime.now(UTC).isoformat(),
            "category": category,
            "node": node,
            "status": status,
            "event_name": event_type,
            "data": payload,
        }
