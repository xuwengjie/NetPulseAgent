from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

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


def is_target_due(target: MonitorTarget, now: datetime) -> bool:
    if not target.enabled:
        return False
    if target.last_checked_at is None:
        return True
    return (now - target.last_checked_at).total_seconds() >= target.interval_seconds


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
    ) -> MonitorTarget | None:
        result = await db.execute(
            select(MonitorTarget).where(MonitorTarget.id == target_id)
        )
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
    ):
        query = select(MonitorTarget)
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
        await db.delete(target)
        await db.flush()
        return True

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
            .order_by(MonitorTarget.last_checked_at.asc().nullsfirst())
        )

    async def run_due_targets(
        self,
        db: AsyncSession,
        now: datetime | None = None,
    ) -> dict:
        current_time = now or utc_now()
        result = await db.execute(
            select(MonitorTarget).where(MonitorTarget.enabled.is_(True))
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
        result = await db.execute(select(MonitorTarget))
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
