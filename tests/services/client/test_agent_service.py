from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from app.schemas.client.agent import AgentPlan, AgentSessionCreate
from app.services.client.agent import AgentOrchestratorService


class FakeDbSession:
    def __init__(self):
        self.added = []
        self.next_id = 1

    def add(self, model):
        self.added.append(model)

    async def flush(self):
        now = datetime.now(timezone.utc)
        for model in self.added:
            if getattr(model, "id", None) is None:
                model.id = self.next_id
                self.next_id += 1
            if getattr(model, "created_at", None) is None:
                model.created_at = now
            if getattr(model, "updated_at", None) is None:
                model.updated_at = now

    async def refresh(self, model):
        return None


class FakePlanner:
    def __init__(self, plan):
        self._plan = plan

    def plan(self, message, previous_context=None):
        return self._plan


class FakeProvider:
    def __init__(self):
        self.agent_reply_called_with = None

    async def generate_agent_reply(self, intent, required_fields, message=None):
        self.agent_reply_called_with = {
            "intent": intent,
            "required_fields": required_fields,
            "message": message,
        }
        return "请补充目标 URL"

    async def generate_diagnosis_report(self, context):
        return f"自然报告: {context.overall_status}"


class FakeDiagnosisService:
    def __init__(self):
        self.called_with = None

    async def create_task_from_agent(
        self,
        db,
        target_url,
        docker_service,
        agent_session_id,
        tools,
    ):
        self.called_with = {
            "target_url": target_url,
            "docker_service": docker_service,
            "agent_session_id": agent_session_id,
            "tools": tools,
        }
        return SimpleNamespace(
            id=33,
            target_url=target_url,
            overall_status="healthy",
            raw_results=[],
            agent_report="规则报告",
        )


@pytest.fixture
def agent_plan_missing_url():
    return AgentPlan(
        intent="slow_http_api",
        target_url=None,
        docker_service=None,
        required_fields=["target_url"],
        tools=[],
        reason="缺少目标 URL",
    )


@pytest.fixture
def agent_plan_ready():
    return AgentPlan(
        intent="general_diagnosis",
        target_url="http://app:8001/api/v1/config/health",
        docker_service="app",
        required_fields=[],
        tools=["http_check"],
        reason="信息完整",
    )


@pytest.mark.asyncio
async def test_create_session_collects_missing_url(agent_plan_missing_url):
    db = FakeDbSession()
    diagnosis = FakeDiagnosisService()
    provider = FakeProvider()
    service = AgentOrchestratorService(
        planner=FakePlanner(agent_plan_missing_url),
        diagnosis=diagnosis,
        llm_provider=provider,
    )

    response = await service.create_session(
        db,
        AgentSessionCreate(message="你是什么模型"),
    )

    assert response.status == "collecting"
    assert response.last_diagnosis_task_id is None
    assert "URL" in response.assistant_message
    assert provider.agent_reply_called_with == {
        "intent": "slow_http_api",
        "required_fields": ["target_url"],
        "message": "你是什么模型",
    }
    assert diagnosis.called_with is None


@pytest.mark.asyncio
async def test_create_session_runs_diagnosis_when_plan_ready(agent_plan_ready):
    db = FakeDbSession()
    diagnosis = FakeDiagnosisService()
    service = AgentOrchestratorService(
        planner=FakePlanner(agent_plan_ready),
        diagnosis=diagnosis,
        llm_provider=FakeProvider(),
    )

    response = await service.create_session(
        db,
        AgentSessionCreate(message="帮我诊断 http://app:8001/api/v1/config/health"),
    )

    assert response.status == "completed"
    assert response.last_diagnosis_task_id == 33
    assert response.assistant_message == "自然报告: healthy"
    assert diagnosis.called_with["tools"] == ["http_check"]
