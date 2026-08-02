from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.models.diagnosis import DiagnosisTask
from app.schemas.client.diagnosis import DiagnosisTaskCreate, DiagnosisTaskResponse
from app.services.common.agent_report import AgentReportService, agent_report_service
from app.services.common.diagnostic_tools import (
    DiagnosticToolRunner,
    determine_overall_status,
)


class DiagnosisService:
    def __init__(
        self,
        tool_runner: DiagnosticToolRunner | None = None,
        report_service: AgentReportService | None = None,
    ):
        self.tool_runner = tool_runner or DiagnosticToolRunner()
        self.report_service = report_service or agent_report_service

    async def create_task(
        self,
        db: AsyncSession,
        task_data: DiagnosisTaskCreate,
    ) -> DiagnosisTaskResponse:
        return await self._create_task_record(
            db=db,
            target_url=str(task_data.target_url),
            docker_service=task_data.docker_service,
            monitor_target_id=None,
        )

    async def create_task_from_monitor(
        self,
        db: AsyncSession,
        target_url: str,
        docker_service: str | None,
        monitor_target_id: int,
    ) -> DiagnosisTaskResponse:
        return await self._create_task_record(
            db=db,
            target_url=target_url,
            docker_service=docker_service,
            monitor_target_id=monitor_target_id,
        )

    async def create_task_from_agent(
        self,
        db: AsyncSession,
        target_url: str,
        docker_service: str | None,
        agent_session_id: int,
        tools: list[str] | None,
    ) -> DiagnosisTaskResponse:
        return await self._create_task_record(
            db=db,
            target_url=target_url,
            docker_service=docker_service,
            monitor_target_id=None,
            agent_session_id=agent_session_id,
            tools=tools,
        )

    async def _create_task_record(
        self,
        db: AsyncSession,
        target_url: str,
        docker_service: str | None,
        monitor_target_id: int | None,
        agent_session_id: int | None = None,
        tools: list[str] | None = None,
    ) -> DiagnosisTaskResponse:
        if tools is None:
            target, results = await run_in_threadpool(
                self.tool_runner.run_all,
                target_url,
                docker_service,
            )
        else:
            target, results = await run_in_threadpool(
                self.tool_runner.run_selected,
                target_url,
                docker_service,
                tools,
            )
        overall_status = determine_overall_status(results)
        agent_report = self.report_service.generate_report(
            target_url=target_url,
            overall_status=overall_status,
            results=results,
        )
        diagnosis_task = DiagnosisTask(
            target_url=target_url,
            host=target.host,
            port=target.port,
            docker_service=docker_service,
            monitor_target_id=monitor_target_id,
            agent_session_id=agent_session_id,
            status="success",
            overall_status=overall_status,
            summary=self._build_summary(overall_status),
            agent_report=agent_report,
            raw_results=[result.to_dict() for result in results],
            error_message=None,
        )

        db.add(diagnosis_task)
        await db.flush()
        await db.refresh(diagnosis_task)

        return DiagnosisTaskResponse.model_validate(diagnosis_task)

    async def get_task(
        self,
        db: AsyncSession,
        task_id: int,
    ) -> Optional[DiagnosisTaskResponse]:
        diagnosis_task = await self.get_task_model(db, task_id)
        if not diagnosis_task:
            return None

        return DiagnosisTaskResponse.model_validate(diagnosis_task)

    @staticmethod
    async def get_task_model(
        db: AsyncSession,
        task_id: int,
    ) -> Optional[DiagnosisTask]:
        query = select(DiagnosisTask).where(DiagnosisTask.id == task_id)
        result = await db.execute(query)
        return result.scalar_one_or_none()

    @staticmethod
    async def get_tasks_query(
        status: str | None = None,
        overall_status: str | None = None,
        target_url: str | None = None,
    ):
        query = select(DiagnosisTask)

        if status:
            query = query.where(DiagnosisTask.status == status)
        if overall_status:
            query = query.where(DiagnosisTask.overall_status == overall_status)
        if target_url:
            query = query.where(DiagnosisTask.target_url.ilike(f"%{target_url}%"))

        return query.order_by(DiagnosisTask.created_at.desc())

    @staticmethod
    def _build_summary(overall_status: str) -> str:
        return {
            "healthy": "诊断完成：正常",
            "warning": "诊断完成：警告",
            "unhealthy": "诊断完成：异常",
            "unknown": "诊断完成：未知",
        }.get(overall_status, "诊断完成：未知")


diagnosis_service = DiagnosisService()
