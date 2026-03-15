from __future__ import annotations

import uuid
from typing import Any

from redis import Redis
from rq import Queue

from app.core.config import get_settings


def enqueue_run_task(run_id: uuid.UUID, payload_data: dict[str, Any]) -> str:
    settings = get_settings()
    redis_conn = Redis.from_url(settings.redis_url)
    queue = Queue(name=settings.rq_queue_name, connection=redis_conn)
    job = queue.enqueue(
        "app.api.routes.runs._execute_run_task",
        str(run_id),
        payload_data,
        job_timeout=settings.rq_job_timeout_sec,
    )
    return str(job.id)
