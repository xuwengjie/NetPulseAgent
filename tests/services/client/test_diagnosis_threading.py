from datetime import datetime, timezone
import threading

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


class ThreadCapturingRunner:
    def __init__(self):
        self.thread_name = None

    def run_all(self, target_url, docker_service=None):
        self.thread_name = threading.current_thread().name
        return (
            ParsedTarget(
                scheme="http",
                host="localhost",
                port=8001,
                path="/api/v1/config/health",
            ),
            [
                ToolResult(
                    tool="http_check",
                    status="success",
                    summary="HTTP 200",
                ),
            ],
        )


@pytest.mark.anyio
async def test_create_task_runs_blocking_diagnostics_in_worker_thread():
    db = FakeDbSession()
    runner = ThreadCapturingRunner()
    service = DiagnosisService(
        tool_runner=runner,
        report_service=AgentReportService(),
    )
    event_loop_thread = threading.current_thread().name

    await service.create_task(
        db,
        DiagnosisTaskCreate(
            target_url="http://localhost:8001/api/v1/config/health",
            docker_service=None,
        ),
    )

    assert runner.thread_name is not None
    assert runner.thread_name != event_loop_thread
