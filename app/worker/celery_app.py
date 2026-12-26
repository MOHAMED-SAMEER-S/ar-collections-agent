"""Celery app + beat schedule.

worker:  celery -A app.worker.celery_app worker -l info
beat:    celery -A app.worker.celery_app beat -l info
"""
from __future__ import annotations

from celery import Celery
from celery.schedules import crontab

from app.config import get_settings

s = get_settings()
celery = Celery("collections", broker=s.redis_url, backend=s.redis_url, include=["app.worker.tasks"])
celery.conf.update(
    timezone=s.timezone,
    enable_utc=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_time_limit=60 * 30,
    beat_schedule={
        "daily-collection-run": {
            "task": "app.worker.tasks.run_collection_cycle_task",
            "schedule": crontab(hour=s.collection_run_hour, minute=0, day_of_week="sun-thu"),  # GCC work week
        },
        "check-broken-promises": {
            "task": "app.worker.tasks.check_broken_promises_task",
            "schedule": crontab(hour=s.collection_run_hour - 1, minute=30),
        },
    },
)
app = celery  # `celery -A app.worker.celery_app` finds this
