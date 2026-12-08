"""Where processing jobs run.

With REDIS_URL set, jobs are pushed to Redis and picked up by `rq worker` processes, so OCR
never blocks the API and you can add workers as the load grows. Without Redis, a small
thread pool inside the API process does the same job, which is enough for local use.
"""

from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache

from .config import settings
from .pipeline.process import process_document


@lru_cache(maxsize=1)
def _pool():
    return ThreadPoolExecutor(max_workers=settings.local_workers, thread_name_prefix="docjob")


@lru_cache(maxsize=1)
def _queue():
    from redis import Redis
    from rq import Queue

    return Queue("documents", connection=Redis.from_url(settings.redis_url), default_timeout=3600)


def enqueue(document_id: int) -> None:
    if settings.redis_url:
        _queue().enqueue(process_document, document_id)
    else:
        _pool().submit(process_document, document_id)


def backend_name() -> str:
    return "redis" if settings.redis_url else "thread-pool"
