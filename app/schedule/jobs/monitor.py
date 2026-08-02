import asyncio
import logging

from celery import shared_task

from app.db.base import create_scheduler_engine, create_scheduler_session_factory
from app.services.client.monitor import monitor_target_service

logger = logging.getLogger(__name__)


async def _run_due_monitor_targets_async() -> dict:
    scheduler_engine = create_scheduler_engine()
    session_factory = create_scheduler_session_factory(scheduler_engine)

    try:
        async with session_factory() as db:
            result = await monitor_target_service.run_due_targets(db)
            await db.commit()
            return result
    except Exception:
        logger.exception("执行巡检目标扫描失败")
        raise
    finally:
        await scheduler_engine.dispose()


@shared_task(name="app.schedule.jobs.monitor.execute_due_monitor_targets")
def execute_due_monitor_targets():
    """扫描并执行到期巡检目标。"""
    return asyncio.run(_run_due_monitor_targets_async())
