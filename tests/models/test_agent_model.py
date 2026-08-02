import sys
import types

from sqlalchemy import JSON

_original_app_core = sys.modules.get("app.core")
_original_app_core_config = sys.modules.get("app.core.config")

config_module = types.ModuleType("app.core.config")
config_module.settings = types.SimpleNamespace(
    POSTGRES_USER="postgres",
    POSTGRES_PASSWORD="postgres",
    POSTGRES_HOST="localhost",
    POSTGRES_PORT=5432,
    POSTGRES_DB="app",
)
sys.modules["app.core.config"] = config_module

core_module = types.ModuleType("app.core")
core_module.config = config_module
sys.modules["app.core"] = core_module

from app.models.diagnosis import AgentMessage, AgentSession, DiagnosisTask

if _original_app_core is None:
    sys.modules.pop("app.core", None)
else:
    sys.modules["app.core"] = _original_app_core

if _original_app_core_config is None:
    sys.modules.pop("app.core.config", None)
else:
    sys.modules["app.core.config"] = _original_app_core_config


def test_agent_session_table_name_and_defaults():
    columns = AgentSession.__table__.columns

    assert AgentSession.__tablename__ == "agent_sessions"
    assert "title" in columns
    assert "status" in columns
    assert "intent" in columns
    assert "target_url" in columns
    assert "docker_service" in columns
    assert "last_diagnosis_task_id" in columns
    assert "summary" in columns
    assert columns["status"].default.arg == "collecting"


def test_agent_session_constructor_assigns_fields():
    session = AgentSession(
        title="接口访问慢",
        intent="slow_http_api",
        target_url="http://app:8001/api/v1/config/health",
        docker_service="app",
        last_diagnosis_task_id=7,
        summary="已完成一次诊断",
    )

    assert session.title == "接口访问慢"
    assert session.intent == "slow_http_api"
    assert session.target_url == "http://app:8001/api/v1/config/health"
    assert session.docker_service == "app"
    assert session.last_diagnosis_task_id == 7
    assert session.summary == "已完成一次诊断"


def test_agent_message_table_name_and_field_assignment():
    columns = AgentMessage.__table__.columns

    assert AgentMessage.__tablename__ == "agent_messages"
    assert "session_id" in columns
    assert "role" in columns
    assert "content" in columns
    assert "message_metadata" in columns
    assert isinstance(columns["message_metadata"].type, JSON)

    message = AgentMessage(
        session_id=3,
        role="assistant",
        content="请补充目标 URL",
        message_metadata={"required_fields": ["target_url"]},
    )

    assert message.session_id == 3
    assert message.role == "assistant"
    assert message.content == "请补充目标 URL"
    assert message.message_metadata == {"required_fields": ["target_url"]}


def test_diagnosis_task_accepts_agent_session_id():
    task = DiagnosisTask(
        target_url="http://app:8001/api/v1/config/health",
        host="app",
        port=8001,
        agent_session_id=42,
    )

    assert task.agent_session_id == 42
