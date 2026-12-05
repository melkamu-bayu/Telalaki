"""Celery worker and beat scheduler (DOC-07 §7).

Queues: default, dispatch, notifications, payments, reports.
Run: ``celery -A telalaki.entrypoints.worker worker -Q default,...``.
"""

from celery import Celery

from telalaki.core.config import get_settings

QUEUES = ("default", "dispatch", "notifications", "payments", "reports")


def create_celery() -> Celery:
    settings = get_settings()
    if settings.redis_url is None:
        raise RuntimeError("REDIS_URL is required for worker and scheduler processes")
    url = settings.redis_url.get_secret_value()
    celery = Celery("telalaki", broker=url, backend=None)
    celery.conf.update(
        task_default_queue="default",
        task_acks_late=True,
        task_reject_on_worker_lost=True,
        worker_prefetch_multiplier=1,
        task_serializer="json",
        accept_content=["json"],
        timezone="UTC",
        enable_utc=True,
        broker_connection_retry_on_startup=True,
    )

    @celery.task(name="system.ping")  # type: ignore[untyped-decorator]
    def ping() -> str:
        return "pong"

    return celery


app = create_celery()
