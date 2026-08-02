from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from app.schemas.client.monitor import (
    MonitorTargetCreate,
    MonitorTargetResponse,
    MonitorTargetUpdate,
)


def test_monitor_create_accepts_valid_target():
    data = MonitorTargetCreate(
        name="\u672c\u5730\u5065\u5eb7\u68c0\u67e5",
        target_url="http://localhost:8001/api/v1/config/health",
        docker_service=" app ",
        interval_seconds=300,
    )

    assert data.name == "\u672c\u5730\u5065\u5eb7\u68c0\u67e5"
    assert str(data.target_url) == "http://localhost:8001/api/v1/config/health"
    assert data.docker_service == "app"
    assert data.enabled is True


def test_monitor_create_rejects_short_interval():
    with pytest.raises(ValidationError):
        MonitorTargetCreate(
            name="\u672c\u5730\u5065\u5eb7\u68c0\u67e5",
            target_url="http://localhost:8001/health",
            interval_seconds=30,
        )


def test_monitor_update_allows_partial_fields():
    data = MonitorTargetUpdate(enabled=False)

    assert data.enabled is False
    assert data.name is None
    assert data.target_url is None


def test_monitor_response_validates_from_model_like_object():
    now = datetime.now(timezone.utc)
    model_like = type(
        "MonitorTargetModelLike",
        (),
        {
            "id": 1,
            "name": "\u672c\u5730\u5065\u5eb7\u68c0\u67e5",
            "target_url": "http://localhost:8001/health",
            "docker_service": "app",
            "enabled": True,
            "interval_seconds": 300,
            "last_checked_at": None,
            "last_diagnosis_task_id": None,
            "last_status": "unknown",
            "failure_count": 0,
            "deleted_at": None,
            "created_at": now,
            "updated_at": now,
        },
    )()

    response = MonitorTargetResponse.model_validate(model_like)

    assert response.id == 1
    assert response.last_status == "unknown"
    assert response.deleted_at is None
