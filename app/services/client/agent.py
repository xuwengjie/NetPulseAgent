from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.diagnosis import AgentMessage, AgentSession
from app.schemas.client.agent import (
    AgentMessageResponse,
    AgentPlan,
    AgentSessionCreate,
    AgentSessionDetail,
    AgentSessionResponse,
)
from app.services.client.diagnosis import DiagnosisService, diagnosis_service
from app.services.common.agent_planner import AgentPlanner
from app.services.common.llm_provider import DiagnosisReportContext, get_llm_provider


class AgentOrchestratorService:
    def __init__(
        self,
        planner: AgentPlanner | None = None,
        diagnosis: DiagnosisService | None = None,
        llm_provider=None,
    ):
        self.planner = planner or AgentPlanner()
        self.diagnosis = diagnosis or diagnosis_service
        self.llm_provider = llm_provider

    async def create_session(
        self,
        db: AsyncSession,
        payload: AgentSessionCreate,
    ) -> AgentSessionResponse:
        plan = self.planner.plan(payload.message)
        session = AgentSession(
            title=payload.message[:120],
            status="collecting" if plan.required_fields else "running",
            intent=plan.intent,
            target_url=plan.target_url,
            docker_service=plan.docker_service,
            summary=plan.reason,
        )
        db.add(session)
        await db.flush()
        await self._add_message(db, session.id, "user", payload.message, {})
        return await self._respond(db, session, plan, payload.message)

    async def continue_session(
        self,
        db: AsyncSession,
        session_id: int,
        message: str,
    ) -> AgentSessionResponse | None:
        session = await self.get_session_model(db, session_id)
        if not session:
            return None

        await self._add_message(db, session.id, "user", message, {})
        plan = self.planner.plan(
            message,
            {
                "target_url": session.target_url,
                "docker_service": session.docker_service,
                "intent": session.intent,
            },
        )
        session.status = "collecting" if plan.required_fields else "running"
        session.intent = plan.intent
        session.target_url = plan.target_url
        session.docker_service = plan.docker_service
        session.summary = plan.reason
        return await self._respond(db, session, plan, message)

    async def _respond(
        self,
        db: AsyncSession,
        session: AgentSession,
        plan: AgentPlan,
        user_message: str,
    ) -> AgentSessionResponse:
        provider = self.llm_provider or get_llm_provider()
        if plan.required_fields:
            assistant_message = await provider.generate_agent_reply(
                plan.intent,
                plan.required_fields,
                user_message,
            )
            await self._add_message(
                db,
                session.id,
                "assistant",
                assistant_message,
                {"plan": plan.model_dump()},
            )
            await db.flush()
            await db.refresh(session)
            return self._to_response(session, assistant_message, plan)

        try:
            diagnosis = await self.diagnosis.create_task_from_agent(
                db,
                plan.target_url,
                plan.docker_service,
                session.id,
                tools=plan.tools,
            )
            session.last_diagnosis_task_id = diagnosis.id
            session.status = "completed"
            assistant_message = await provider.generate_diagnosis_report(
                DiagnosisReportContext(
                    target_url=diagnosis.target_url,
                    overall_status=diagnosis.overall_status,
                    results=diagnosis.raw_results,
                    fallback_report=diagnosis.agent_report or "",
                )
            )
        except Exception as exc:
            session.status = "failed"
            assistant_message = f"Agent 执行诊断失败：{exc}"

        await self._add_message(
            db,
            session.id,
            "assistant",
            assistant_message,
            {
                "plan": plan.model_dump(),
                "diagnosis_task_id": session.last_diagnosis_task_id,
            },
        )
        await db.flush()
        await db.refresh(session)
        return self._to_response(session, assistant_message, plan)

    @staticmethod
    async def _add_message(
        db: AsyncSession,
        session_id: int,
        role: str,
        content: str,
        metadata: dict,
    ) -> AgentMessage:
        message = AgentMessage(
            session_id=session_id,
            role=role,
            content=content,
            message_metadata=metadata,
        )
        db.add(message)
        await db.flush()
        return message

    @staticmethod
    async def get_session_model(
        db: AsyncSession,
        session_id: int,
    ) -> AgentSession | None:
        result = await db.execute(
            select(AgentSession).where(AgentSession.id == session_id)
        )
        return result.scalar_one_or_none()

    async def get_session_detail(
        self,
        db: AsyncSession,
        session_id: int,
    ) -> AgentSessionDetail | None:
        session = await self.get_session_model(db, session_id)
        if not session:
            return None
        result = await db.execute(
            select(AgentMessage)
            .where(AgentMessage.session_id == session_id)
            .order_by(AgentMessage.created_at.asc())
        )
        messages = [
            AgentMessageResponse.model_validate(message)
            for message in result.scalars().all()
        ]
        assistant_message = messages[-1].content if messages else ""
        response = self._to_response(session, assistant_message, None)
        return AgentSessionDetail(**response.model_dump(), messages=messages)

    @staticmethod
    async def get_sessions_query():
        return select(AgentSession).order_by(AgentSession.created_at.desc())

    @staticmethod
    def _to_response(
        session: AgentSession,
        assistant_message: str,
        plan: AgentPlan | None,
    ) -> AgentSessionResponse:
        return AgentSessionResponse(
            id=session.id,
            title=session.title,
            status=session.status,
            intent=session.intent,
            target_url=session.target_url,
            docker_service=session.docker_service,
            last_diagnosis_task_id=session.last_diagnosis_task_id,
            summary=session.summary,
            assistant_message=assistant_message,
            plan=plan,
            created_at=session.created_at,
            updated_at=session.updated_at,
        )


agent_service = AgentOrchestratorService()
