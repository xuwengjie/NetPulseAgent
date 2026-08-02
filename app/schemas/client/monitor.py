from datetime import datetime
from typing import Optional

from pydantic import AnyHttpUrl, Field, field_validator

from app.schemas.base import BaseResponseSchema, BaseSchema


class MonitorTargetCreate(BaseSchema):
    name: str = Field(..., min_length=1, max_length=100, description="\u5de1\u68c0\u76ee\u6807\u540d\u79f0")
    target_url: AnyHttpUrl = Field(..., description="\u9700\u8981\u5de1\u68c0\u7684 HTTP/HTTPS \u5730\u5740")
    docker_service: Optional[str] = Field(None, description="\u53ef\u9009 Docker Compose \u670d\u52a1\u540d")
    enabled: bool = Field(True, description="\u662f\u5426\u542f\u7528\u5de1\u68c0")
    interval_seconds: int = Field(
        300,
        ge=60,
        le=86400,
        description="\u5de1\u68c0\u95f4\u9694\uff0c\u5355\u4f4d\u79d2",
    )

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("\u5de1\u68c0\u76ee\u6807\u540d\u79f0\u4e0d\u80fd\u4e3a\u7a7a")
        return normalized

    @field_validator("docker_service")
    @classmethod
    def normalize_docker_service(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None


class MonitorTargetUpdate(BaseSchema):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    target_url: Optional[AnyHttpUrl] = None
    docker_service: Optional[str] = None
    enabled: Optional[bool] = None
    interval_seconds: Optional[int] = Field(None, ge=60, le=86400)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        normalized = value.strip()
        if not normalized:
            raise ValueError("\u5de1\u68c0\u76ee\u6807\u540d\u79f0\u4e0d\u80fd\u4e3a\u7a7a")
        return normalized

    @field_validator("docker_service")
    @classmethod
    def normalize_docker_service(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None


class MonitorTargetResponse(BaseResponseSchema):
    name: str
    target_url: str
    docker_service: Optional[str] = None
    enabled: bool
    interval_seconds: int
    last_checked_at: Optional[datetime] = None
    last_diagnosis_task_id: Optional[int] = None
    last_status: str
    failure_count: int
    deleted_at: Optional[datetime] = None


class MonitorTargetStatisticsResponse(BaseSchema):
    total: int
    enabled: int
    disabled: int
    by_status: dict[str, int]
    recent_unhealthy_targets: list[MonitorTargetResponse]


class MonitorTrendHourResponse(BaseSchema):
    hour: str
    total: int
    healthy: int
    warning: int
    unhealthy: int
    unknown: int
    abnormal: int


class MonitorTrendTargetResponse(BaseSchema):
    id: int
    name: str
    abnormal_count: int
    failure_count: int
    last_status: str


class MonitorTrendResponse(BaseSchema):
    window_hours: int
    total: int
    healthy: int
    warning: int
    unhealthy: int
    unknown: int
    abnormal: int
    abnormal_rate: float
    by_hour: list[MonitorTrendHourResponse]
    top_unhealthy_targets: list[MonitorTrendTargetResponse]
