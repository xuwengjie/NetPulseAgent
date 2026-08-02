from datetime import datetime
from typing import Any, Optional

from pydantic import Field, field_validator

from app.schemas.base import BaseResponseSchema, BaseSchema


ALLOWED_AGENT_TOOLS = {
    "dns_lookup",
    "ping_check",
    "tcp_check",
    "http_check",
    "docker_status",
    "docker_logs",
}

ALLOWED_AGENT_INTENTS = {
    "general_diagnosis",
    "slow_http_api",
    "service_down",
    "docker_issue",
    "external_access_issue",
    "unknown",
}


class AgentSessionCreate(BaseSchema):
    message: str = Field(..., min_length=1, max_length=2000)

    @field_validator("message")
    @classmethod
    def normalize_message(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("消息不能为空")
        return normalized


class AgentMessageCreate(AgentSessionCreate):
    pass


class AgentPlan(BaseSchema):
    intent: str
    target_url: Optional[str] = None
    docker_service: Optional[str] = None
    required_fields: list[str] = Field(default_factory=list)
    tools: list[str] = Field(default_factory=list)
    reason: str

    @field_validator("intent")
    @classmethod
    def validate_intent(cls, value: str) -> str:
        if value not in ALLOWED_AGENT_INTENTS:
            raise ValueError(f"不支持的 Agent 意图: {value}")
        return value

    @field_validator("tools")
    @classmethod
    def validate_tools(cls, value: list[str]) -> list[str]:
        invalid = [tool for tool in value if tool not in ALLOWED_AGENT_TOOLS]
        if invalid:
            raise ValueError(f"不支持的诊断工具: {', '.join(invalid)}")
        return value


class AgentMessageResponse(BaseResponseSchema):
    session_id: int
    role: str
    content: str
    message_metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime


class AgentSessionResponse(BaseResponseSchema):
    title: str
    status: str
    intent: Optional[str] = None
    target_url: Optional[str] = None
    docker_service: Optional[str] = None
    last_diagnosis_task_id: Optional[int] = None
    summary: Optional[str] = None
    assistant_message: str
    plan: Optional[AgentPlan] = None
    created_at: datetime
    updated_at: datetime


class AgentSessionDetail(AgentSessionResponse):
    messages: list[AgentMessageResponse] = Field(default_factory=list)
