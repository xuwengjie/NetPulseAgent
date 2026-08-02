from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from app.schemas.client.agent import (
    AgentMessageCreate,
    AgentMessageResponse,
    AgentPlan,
    AgentSessionCreate,
    AgentSessionDetail,
    AgentSessionResponse,
)


def test_agent_session_create_strips_message():
    payload = AgentSessionCreate(message="  我的接口访问很慢  ")

    assert payload.message == "我的接口访问很慢"


def test_agent_message_create_rejects_blank_message():
    with pytest.raises(ValidationError):
        AgentMessageCreate(message="   ")


def test_agent_message_create_rejects_too_long_message():
    with pytest.raises(ValidationError):
        AgentMessageCreate(message="x" * 2001)


def test_agent_plan_rejects_non_whitelisted_tool():
    with pytest.raises(ValidationError):
        AgentPlan(
            intent="general_diagnosis",
            target_url="http://app:8001/api/v1/config/health",
            docker_service="app",
            required_fields=[],
            tools=["rm_rf"],
            reason="不安全工具",
        )


def test_agent_response_schemas_validate_model_like_objects():
    now = datetime.now(timezone.utc)
    message = AgentMessageResponse(
        id=1,
        session_id=2,
        role="assistant",
        content="请补充目标 URL",
        message_metadata={"required_fields": ["target_url"]},
        created_at=now,
        updated_at=now,
    )
    response = AgentSessionResponse(
        id=2,
        title="接口慢",
        status="collecting",
        intent="slow_http_api",
        target_url=None,
        docker_service=None,
        last_diagnosis_task_id=None,
        summary="缺少目标 URL",
        assistant_message="请补充目标 URL",
        plan=None,
        created_at=now,
        updated_at=now,
    )
    detail = AgentSessionDetail(**response.model_dump(), messages=[message])

    assert detail.id == 2
    assert detail.messages[0].message_metadata == {"required_fields": ["target_url"]}
