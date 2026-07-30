from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.diagnosis import DiagnosisTask
from app.schemas.backoffice.diagnosis import BackofficeDiagnosisTaskResponse


class BackofficeDiagnosisService:
    @staticmethod
    async def get_tasks_query(
        status: str | None = None,
        overall_status: str | None = None,
        target_url: str | None = None,
        docker_service: str | None = None,
    ):
        query = select(DiagnosisTask)

        if status:
            query = query.where(DiagnosisTask.status == status)
        if overall_status:
            query = query.where(DiagnosisTask.overall_status == overall_status)
        if target_url:
            query = query.where(DiagnosisTask.target_url.ilike(f"%{target_url}%"))
        if docker_service:
            query = query.where(DiagnosisTask.docker_service == docker_service)

        return query.order_by(DiagnosisTask.created_at.desc())

    @staticmethod
    async def get_task(
        db: AsyncSession,
        task_id: int,
    ) -> BackofficeDiagnosisTaskResponse | None:
        query = select(DiagnosisTask).where(DiagnosisTask.id == task_id)
        result = await db.execute(query)
        diagnosis_task = result.scalar_one_or_none()
        if not diagnosis_task:
            return None

        return BackofficeDiagnosisTaskResponse.model_validate(diagnosis_task)

    @staticmethod
    async def get_statistics(db: AsyncSession) -> dict:
        total = await db.scalar(select(func.count()).select_from(DiagnosisTask))
        grouped_query = select(DiagnosisTask.overall_status, func.count()).group_by(
            DiagnosisTask.overall_status
        )
        grouped_result = await db.execute(grouped_query)
        by_overall_status = {row[0]: row[1] for row in grouped_result.all()}

        return {
            "total": total or 0,
            "by_overall_status": by_overall_status,
        }


backoffice_diagnosis_service = BackofficeDiagnosisService()
