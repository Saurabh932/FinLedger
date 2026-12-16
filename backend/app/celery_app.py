from celery import Celery  # type: ignore[import-untyped]
from celery.schedules import crontab  # type: ignore[import-untyped]

from app.core.config import get_settings
from app.core.logging import configure_logging

settings = get_settings()
configure_logging()

celery_app = Celery(
    "finledger",
    broker=settings.CELERY_BROKER_URL,
    include=["app.tasks.statement_exports"],
)
celery_app.conf.update(
    accept_content=["json"],
    task_serializer="json",
    task_ignore_result=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    broker_connection_retry_on_startup=True,
    broker_connection_timeout=1,
    broker_transport_options={
        "socket_connect_timeout": 1,
        "socket_timeout": 1,
    },
    task_time_limit=300,
    task_soft_time_limit=270,
    timezone="UTC",
    beat_schedule={
        "recover-statement-export-jobs": {
            "task": "app.tasks.statement_exports.recover_pending_jobs",
            "schedule": crontab(minute="*/5"),
        },
        "expire-statement-export-jobs": {
            "task": "app.tasks.statement_exports.expire_completed_jobs",
            "schedule": crontab(minute="*/30"),
        },
    },
)
