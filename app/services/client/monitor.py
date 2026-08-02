from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.diagnosis import DiagnosisTask
from app.models.monitor import MonitorTarget
from app.schemas.client.diagnosis import DiagnosisTaskResponse
from app.schemas.client.monitor import (
    MonitorTargetCreate,
    MonitorTargetResponse,
    MonitorTargetUpdate,
)
from app.services.client.diagnosis import DiagnosisService, diagnosis_service
from app.services.common.diagnostic_tools import validate_docker_service_name


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def is_abnormal_status(status: str | None) -> bool:
    return (status or "unknown") != "healthy"


def is_target_due(target: MonitorTarget, now: datetime) -> bool:
    if getattr(target, "deleted_at", None) is not None:
        return False
    if not target.enabled:
        return False
    if target.last_checked_at is None:
        return True
    return (now - target.last_checked_at).total_seconds() >= target.interval_seconds


def _to_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _hour_start(value: datetime) -> datetime:
    value = _to_utc(value)
    return value.replace(minute=0, second=0, microsecond=0)


def _empty_hour_buckets(window_start: datetime, now: datetime) -> dict[datetime, dict]:
    current = _hour_start(window_start)
    end = _hour_start(now)
    buckets = {}
    while current <= end:
        buckets[current] = {
            "hour": current.strftime("%m-%d %H:00"),
            "total": 0,
            "healthy": 0,
            "warning": 0,
            "unhealthy": 0,
            "unknown": 0,
            "abnormal": 0,
        }
        current += timedelta(hours=1)
    return buckets


def build_monitor_trend_summary(
    targets,
    tasks,
    now: datetime,
    hours: int,
    top_limit: int = 5,
    include_deleted: bool = False,
) -> dict:
    current_time = _to_utc(now)
    window_start = current_time - timedelta(hours=hours)
    visible_targets = [
        target
        for target in targets
        if include_deleted or getattr(target, "deleted_at", None) is None
    ]
    target_by_id = {target.id: target for target in visible_targets}
    buckets = _empty_hour_buckets(window_start, current_time)
    counts = {
        "healthy": 0,
        "warning": 0,
        "unhealthy": 0,
        "unknown": 0,
    }
    abnormal_by_target: dict[int, int] = {}
    total = 0

    for task in tasks:
        monitor_target_id = getattr(task, "monitor_target_id", None)
        if monitor_target_id is None:
            continue
        if monitor_target_id not in target_by_id:
            continue

        created_at = _to_utc(getattr(task, "created_at"))
        if created_at < window_start or created_at > current_time:
            continue

        status = getattr(task, "overall_status", None) or "unknown"
        if status not in counts:
            status = "unknown"

        total += 1
        counts[status] += 1

        bucket = buckets[_hour_start(created_at)]
        bucket["total"] += 1
        bucket[status] += 1

        if is_abnormal_status(status):
            bucket["abnormal"] += 1
            abnormal_by_target[monitor_target_id] = (
                abnormal_by_target.get(monitor_target_id, 0) + 1
            )

    abnormal = counts["warning"] + counts["unhealthy"] + counts["unknown"]
    top_unhealthy_targets = []
    for target_id, abnormal_count in sorted(
        abnormal_by_target.items(),
        key=lambda item: item[1],
        reverse=True,
    )[:top_limit]:
        target = target_by_id.get(target_id)
        top_unhealthy_targets.append(
            {
                "id": target_id,
                "name": getattr(target, "name", f"目标 #{target_id}"),
                "abnormal_count": abnormal_count,
                "failure_count": getattr(target, "failure_count", 0) if target else 0,
                "last_status": getattr(target, "last_status", "unknown")
                if target
                else "unknown",
            }
        )

    return {
        "window_hours": hours,
        "total": total,
        "healthy": counts["healthy"],
        "warning": counts["warning"],
        "unhealthy": counts["unhealthy"],
        "unknown": counts["unknown"],
        "abnormal": abnormal,
        "abnormal_rate": round((abnormal / total) * 100, 2) if total else 0.0,
        "by_hour": list(buckets.values()),
        "top_unhealthy_targets": top_unhealthy_targets,
    }


class MonitorTargetService:
    def __init__(self, diagnosis: DiagnosisService | None = None):
        self.diagnosis = diagnosis or diagnosis_service

    async def create_target(
        self,
        db: AsyncSession,
        data: MonitorTargetCreate,
    ) -> MonitorTargetResponse:
        docker_service = validate_docker_service_name(data.docker_service)
        target = MonitorTarget(
            name=data.name,
            target_url=str(data.target_url),
            docker_service=docker_service,
            enabled=data.enabled,
            interval_seconds=data.interval_seconds,
            last_status="unknown",
            failure_count=0,
        )
        db.add(target)
        await db.flush()
        await db.refresh(target)
        return MonitorTargetResponse.model_validate(target)

    async def get_target_model(
        self,
        db: AsyncSession,
        target_id: int,
        include_deleted: bool = False,
    ) -> MonitorTarget | None:
        query = select(MonitorTarget).where(MonitorTarget.id == target_id)
        if not include_deleted:
            query = query.where(MonitorTarget.deleted_at.is_(None))
        result = await db.execute(query)
        return result.scalar_one_or_none()

    async def get_target(
        self,
        db: AsyncSession,
        target_id: int,
    ) -> MonitorTargetResponse | None:
        target = await self.get_target_model(db, target_id)
        if not target:
            return None
        return MonitorTargetResponse.model_validate(target)

    @staticmethod
    async def get_targets_query(
        enabled: bool | None = None,
        last_status: str | None = None,
        name: str | None = None,
        include_deleted: bool = False,
    ):
        query = select(MonitorTarget)
        if not include_deleted:
            query = query.where(MonitorTarget.deleted_at.is_(None))
        if enabled is not None:
            query = query.where(MonitorTarget.enabled == enabled)
        if last_status:
            query = query.where(MonitorTarget.last_status == last_status)
        if name:
            query = query.where(MonitorTarget.name.ilike(f"%{name}%"))
        return query.order_by(MonitorTarget.created_at.desc())

    async def update_target(
        self,
        db: AsyncSession,
        target_id: int,
        data: MonitorTargetUpdate,
    ) -> MonitorTargetResponse | None:
        target = await self.get_target_model(db, target_id)
        if not target:
            return None

        updates = data.model_dump(exclude_unset=True)
        if "target_url" in updates and updates["target_url"] is not None:
            updates["target_url"] = str(updates["target_url"])
        if "docker_service" in updates:
            updates["docker_service"] = validate_docker_service_name(
                updates["docker_service"]
            )

        for field, value in updates.items():
            setattr(target, field, value)

        await db.flush()
        await db.refresh(target)
        return MonitorTargetResponse.model_validate(target)

    async def delete_target(self, db: AsyncSession, target_id: int) -> bool:
        target = await self.get_target_model(db, target_id)
        if not target:
            return False
        target.enabled = False
        target.deleted_at = utc_now()
        await db.flush()
        return True

    async def restore_target(
        self,
        db: AsyncSession,
        target_id: int,
    ) -> MonitorTargetResponse | None:
        target = await self.get_target_model(
            db,
            target_id,
            include_deleted=True,
        )
        if not target:
            return None
        target.enabled = True
        target.deleted_at = None
        await db.flush()
        await db.refresh(target)
        return MonitorTargetResponse.model_validate(target)

    async def set_enabled(
        self,
        db: AsyncSession,
        target_id: int,
        enabled: bool,
    ) -> MonitorTargetResponse | None:
        target = await self.get_target_model(db, target_id)
        if not target:
            return None
        target.enabled = enabled
        await db.flush()
        await db.refresh(target)
        return MonitorTargetResponse.model_validate(target)

    async def run_target(
        self,
        db: AsyncSession,
        target_id: int,
    ) -> DiagnosisTaskResponse | None:
        target = await self.get_target_model(db, target_id)
        if not target:
            return None

        diagnosis = await self.diagnosis.create_task_from_monitor(
            db=db,
            target_url=target.target_url,
            docker_service=target.docker_service,
            monitor_target_id=target.id,
        )
        self._apply_diagnosis_result(target, diagnosis)
        await db.flush()
        await db.refresh(target)
        return diagnosis

    @staticmethod
    async def find_due_targets_query(now: datetime):
        return (
            select(MonitorTarget)
            .where(MonitorTarget.enabled.is_(True))
            .where(MonitorTarget.deleted_at.is_(None))
            .order_by(MonitorTarget.last_checked_at.asc().nullsfirst())
        )

    async def run_due_targets(
        self,
        db: AsyncSession,
        now: datetime | None = None,
    ) -> dict:
        current_time = now or utc_now()
        result = await db.execute(
            select(MonitorTarget)
            .where(MonitorTarget.enabled.is_(True))
            .where(MonitorTarget.deleted_at.is_(None))
        )
        targets = result.scalars().all()
        checked = 0
        skipped = 0
        failed = 0

        for target in targets:
            if not is_target_due(target, current_time):
                skipped += 1
                continue
            try:
                await self.run_target(db, target.id)
                checked += 1
            except Exception:
                failed += 1

        return {"checked": checked, "skipped": skipped, "failed": failed}

    async def get_statistics(self, db: AsyncSession) -> dict:
        result = await db.execute(
            select(MonitorTarget).where(MonitorTarget.deleted_at.is_(None))
        )
        targets = result.scalars().all()
        by_status = {"healthy": 0, "warning": 0, "unhealthy": 0, "unknown": 0}
        enabled = 0
        recent_unhealthy_targets = []

        for target in targets:
            if target.enabled:
                enabled += 1
            status = target.last_status or "unknown"
            by_status[status] = by_status.get(status, 0) + 1
            if status in {"warning", "unhealthy", "unknown"}:
                recent_unhealthy_targets.append(target)

        recent_unhealthy_targets = sorted(
            recent_unhealthy_targets,
            key=lambda item: item.failure_count or 0,
            reverse=True,
        )[:5]

        return {
            "total": len(targets),
            "enabled": enabled,
            "disabled": len(targets) - enabled,
            "by_status": by_status,
            "recent_unhealthy_targets": [
                MonitorTargetResponse.model_validate(target)
                for target in recent_unhealthy_targets
            ],
        }

    async def get_trends(
        self,
        db: AsyncSession,
        hours: int = 24,
        include_deleted: bool = False,
    ) -> dict:
        current_time = utc_now()
        window_start = current_time - timedelta(hours=hours)
        targets_query = select(MonitorTarget)
        if not include_deleted:
            targets_query = targets_query.where(MonitorTarget.deleted_at.is_(None))
        targets_result = await db.execute(targets_query)
        tasks_result = await db.execute(
            select(DiagnosisTask)
            .where(DiagnosisTask.monitor_target_id.isnot(None))
            .where(DiagnosisTask.created_at >= window_start)
            .order_by(DiagnosisTask.created_at.asc())
        )

        return build_monitor_trend_summary(
            targets=targets_result.scalars().all(),
            tasks=tasks_result.scalars().all(),
            now=current_time,
            hours=hours,
            include_deleted=include_deleted,
        )

    async def get_target_history(
        self,
        db: AsyncSession,
        target_id: int,
        limit: int = 20,
    ) -> dict | None:
        target = await self.get_target_model(
            db,
            target_id,
            include_deleted=True,
        )
        if not target:
            return None

        result = await db.execute(
            select(DiagnosisTask)
            .where(DiagnosisTask.monitor_target_id == target_id)
            .order_by(DiagnosisTask.created_at.desc())
            .limit(limit)
        )
        tasks = result.scalars().all()

        return {
            "target": MonitorTargetResponse.model_validate(target),
            "items": [
                DiagnosisTaskResponse.model_validate(task)
                for task in tasks
            ],
        }

    @staticmethod
    def _apply_diagnosis_result(
        target: MonitorTarget,
        diagnosis: DiagnosisTaskResponse,
    ) -> None:
        target.last_checked_at = utc_now()
        target.last_diagnosis_task_id = diagnosis.id
        target.last_status = diagnosis.overall_status
        if diagnosis.overall_status == "healthy":
            target.failure_count = 0
        else:
            target.failure_count = (target.failure_count or 0) + 1


monitor_target_service = MonitorTargetService()
