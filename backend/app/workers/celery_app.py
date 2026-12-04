from celery import Celery

from app.core.config import settings

celery_app = Celery("salesqa", broker=settings.redis_url, backend=settings.redis_url)
celery_app.conf.update(task_track_started=True, task_serializer="json", result_serializer="json", accept_content=["json"],
    task_time_limit=7200, task_soft_time_limit=6900, worker_prefetch_multiplier=1,
    beat_schedule={"reap-stuck-processing-jobs": {
        "task": "app.workers.tasks.reap_stuck_jobs", "schedule": 300.0,
    }})
celery_app.autodiscover_tasks(["app.workers"])
