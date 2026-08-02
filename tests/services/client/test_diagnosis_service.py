from datetime import datetime, timezone

import pytest

from app.schemas.client.diagnosis import DiagnosisTaskCreate
from app.services.client.diagnosis import DiagnosisService
from app.services.common.agent_report import AgentReportService
from app.services.common.diagnostic_tools import ParsedTarget, ToolResult


class FakeDbSession:
    def __init__(self):
        self.added = None

    def add(self, model):
        self.added = model

    async def flush(self):
        self.added.id = 1
        now = datetime.now(timezone.utc)
        self.added.created_at = now
        self.added.updated_at = now

    async def refresh(self, model):
        return None


class FakeHealthyRunner:
    def run_all(self, target_url, docker_service=None):
        return (
            ParsedTarget(
                scheme="http",
                host="localhost",
                port=8001,
                path="/api/v1/config/health",
            ),
            [
                ToolResult(tool="dns_lookup", status="success", summary="DNS 正常"),
                ToolResult(
                    tool="tcp_check", status="success", summary="TCP 端口 8001 可达"
                ),
            ],
        )


class FakeFailedRunner:
    def run_all(self, target_url, docker_service=None):
        return (
            ParsedTarget(
                scheme="http",
                host="localhost",
                port=8001,
                path="/api/v1/config/health",
            ),
            [
                ToolResult(
                    tool="tcp_check",
                    status="failed",
                    summary="TCP 端口 8001 不可达",
                )
            ],
        )


class FakeSelectedRunner(FakeHealthyRunner):
    def __init__(self):
        self.selected_tools = None

    def run_selected(self, target_url, docker_service=None, tools=None):
        self.selected_tools = tools
        return (
            ParsedTarget(
                scheme="http",
                host="localhost",
                port=8001,
                path="/api/v1/config/health",
            ),
            [ToolResult(tool="http_check", status="success", summary="HTTP 正常")],
        )


@pytest.mark.anyio
async def test_create_task_persists_successful_diagnosis():
    db = FakeDbSession()
    service = DiagnosisService(
        tool_runner=FakeHealthyRunner(),
        report_service=AgentReportService(),
    )

    response = await service.create_task(
        db,
        DiagnosisTaskCreate(
            target_url="http://localhost:8001/api/v1/config/health",
            docker_service=None,
        ),
    )

    assert response.id == 1
    assert response.host == "localhost"
    assert response.port == 8001
    assert response.status == "success"
    assert response.overall_status == "healthy"
    assert response.summary == "诊断完成：正常"
    assert "总体状态：正常" in response.agent_report
    assert db.added.raw_results[0]["tool"] == "dns_lookup"


@pytest.mark.anyio
async def test_create_task_marks_failed_tool_as_unhealthy():
    db = FakeDbSession()
    service = DiagnosisService(
        tool_runner=FakeFailedRunner(),
        report_service=AgentReportService(),
    )

    response = await service.create_task(
        db,
        DiagnosisTaskCreate(
            target_url="http://localhost:8001/api/v1/config/health",
            docker_service="app",
        ),
    )

    assert response.status == "success"
    assert response.overall_status == "unhealthy"
    assert response.summary == "诊断完成：异常"
    assert "TCP 端口 8001 不可达" in response.agent_report


@pytest.mark.anyio
async def test_create_task_from_monitor_persists_monitor_target_id():
    db = FakeDbSession()
    service = DiagnosisService(
        tool_runner=FakeHealthyRunner(),
        report_service=AgentReportService(),
    )

    response = await service.create_task_from_monitor(
        db=db,
        target_url="http://localhost:8001/api/v1/config/health",
        docker_service="app",
        monitor_target_id=7,
    )

    assert response.monitor_target_id == 7
    assert db.added.monitor_target_id == 7
    assert response.overall_status == "healthy"


@pytest.mark.anyio
async def test_create_task_from_agent_persists_agent_session_id_and_selected_tools():
    db = FakeDbSession()
    runner = FakeSelectedRunner()
    service = DiagnosisService(
        tool_runner=runner,
        report_service=AgentReportService(),
    )

    response = await service.create_task_from_agent(
        db=db,
        target_url="http://localhost:8001/api/v1/config/health",
        docker_service="app",
        agent_session_id=9,
        tools=["http_check"],
    )

    assert response.agent_session_id == 9
    assert db.added.agent_session_id == 9
    assert runner.selected_tools == ["http_check"]
