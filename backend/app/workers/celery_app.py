from celery import Celery

from app.core.config import get_settings

celery = Celery("regulens", broker=get_settings().redis_url or "memory://")
celery.conf.update(task_acks_late=True, worker_prefetch_multiplier=1, broker_connection_retry_on_startup=True)


@celery.task(name="regulens.run_job")
def run_job_task(job_id: str):
    from .queue import run_job

    return run_job(job_id)
