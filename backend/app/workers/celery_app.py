import os
from celery import Celery
from celery.schedules import crontab

broker_url = os.getenv("CELERY_BROKER_URL") or os.getenv("REDIS_URL") or "redis://localhost:6379/1"
result_backend = os.getenv("CELERY_RESULT_BACKEND") or os.getenv("REDIS_URL") or "redis://localhost:6379/2"

celery_app = Celery(
    "university_erp",
    broker=broker_url,
    backend=result_backend,
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="Asia/Kolkata",
    enable_utc=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    beat_schedule={
        "retry-failed-notifications-every-5m": {
            "task": "university_erp.notifications.retry_failed",
            "schedule": crontab(minute="*/5"),
        },
        "workflow-sla-escalation-scan-every-15m": {
            "task": "university_erp.workflows.process_sla",
            "schedule": crontab(minute="*/15"),
        },
        "scheduled-executive-reports-daily-0700": {
            "task": "university_erp.intelligence.run_reports",
            "schedule": crontab(hour=7, minute=0),
        },
    },
)


@celery_app.task(name="university_erp.notifications.retry_failed")
def task_retry_failed_notifications(limit: int = 50) -> int:
    from app.platform.notifications.tasks import retry_failed_notifications_task

    return retry_failed_notifications_task(limit=limit)


@celery_app.task(name="university_erp.workflows.process_sla")
def task_process_workflow_sla() -> dict:
    from app.platform.workflows.tasks import process_workflow_sla_escalations_task

    return process_workflow_sla_escalations_task()


@celery_app.task(name="university_erp.intelligence.run_reports")
def task_run_scheduled_reports() -> int:
    from app.domains.communications.tasks import execute_scheduled_reports_task

    return execute_scheduled_reports_task()
