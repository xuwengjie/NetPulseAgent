import os
from celery import Celery
from app.core.config import settings

# 配置 Celery
celery_app = Celery(
    "tasks",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    include=[
        "app.schedule.celery_job",  # 主任务注册模块
        "app.schedule.jobs.demo",
        "app.schedule.jobs.monitor",
    ]
)

# 配置 Celery Beat（定时任务调度）
celery_app.conf.beat_schedule = {
    "netpulse-monitor-scan-every-minute": {
        "task": "app.schedule.jobs.monitor.execute_due_monitor_targets",
        "schedule": 60.0,
        "options": {"queue": "scheduled_tasks"},
    },
}

celery_app.conf.timezone = 'UTC'
celery_app.conf.task_queues = {
    'scheduled_tasks': {
        'exchange': 'scheduled_tasks',
        'routing_key': 'scheduled_tasks',
    }
}

# 可选：配置其他 Celery 设置
celery_app.conf.update(
    task_serializer='json',
    accept_content=['json'],
    result_serializer='json',
    task_track_started=True,
    worker_concurrency=os.cpu_count(),
    task_time_limit=30 * 60,  # 30 minutes time limit
    task_soft_time_limit=15 * 60,  # 15 minutes soft time limit
)
