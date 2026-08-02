from datetime import datetime
from typing import Any, Optional

from pydantic import AnyHttpUrl, Field, field_validator

from app.schemas.base import BaseResponseSchema, BaseSchema


class DiagnosisTaskCreate(BaseSchema):
    target_url: AnyHttpUrl = Field(..., description="需要诊断的 HTTP/HTTPS 地址")
    docker_service: Optional[str] = Field(
        None, description="可选 Docker Compose 服务名"
    )

    @field_validator("docker_service")
    @classmethod
    def normalize_docker_service(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None

        normalized = value.strip()
        return normalized or None


class DiagnosisTaskResponse(BaseResponseSchema):
    target_url: str
    host: str
    port: int
    docker_service: Optional[str] = None
    monitor_target_id: Optional[int] = None
    agent_session_id: Optional[int] = None
    status: str
    overall_status: str
    summary: Optional[str] = None
    agent_report: Optional[str] = None
    raw_results: list[dict[str, Any]]
    error_message: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def model_validate(cls, diagnosis_task):
        return super().model_validate(diagnosis_task)
