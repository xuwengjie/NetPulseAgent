from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from app.schemas.backoffice.diagnosis import BackofficeDiagnosisTaskFilter
from app.schemas.client.diagnosis import DiagnosisTaskCreate, DiagnosisTaskResponse


def test_create_schema_accepts_target_url_without_docker_service():
    data = DiagnosisTaskCreate(target_url="http://localhost:8001/health")

    assert str(data.target_url) == "http://localhost:8001/health"
    assert data.docker_service is None


def test_create_schema_rejects_invalid_url():
    with pytest.raises(ValidationError):
        DiagnosisTaskCreate(target_url="not-a-url")


def test_create_schema_strips_empty_docker_service():
    data = DiagnosisTaskCreate(
        target_url="http://localhost:8001/health",
        docker_service="   ",
    )

    assert data.docker_service is None


def test_response_schema_validates_from_model_like_object():
    model_like = type(
        "DiagnosisTaskModelLike",
        (),
        {
            "id": 1,
            "target_url": "http://localhost:8001/health",
            "host": "localhost",
            "port": 8001,
            "docker_service": "app",
            "monitor_target_id": None,
            "agent_session_id": 12,
            "status": "success",
            "overall_status": "healthy",
            "summary": "服务正常",
            "agent_report": "总体状态：正常",
            "raw_results": [],
            "error_message": None,
            "created_at": datetime.now(timezone.utc),
            "updated_at": datetime.now(timezone.utc),
        },
    )()

    response = DiagnosisTaskResponse.model_validate(model_like)

    assert response.id == 1
    assert response.target_url == "http://localhost:8001/health"
    assert response.monitor_target_id is None
    assert response.agent_session_id == 12
    assert response.raw_results == []


def test_backoffice_filter_accepts_status_fields():
    filters = BackofficeDiagnosisTaskFilter(
        status="success",
        overall_status="healthy",
        target_url="localhost",
    )

    assert filters.status == "success"
    assert filters.overall_status == "healthy"
    assert filters.target_url == "localhost"
