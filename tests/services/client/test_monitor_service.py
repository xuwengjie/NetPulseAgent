from datetime import datetime, timedelta, timezone

import pytest

from app.schemas.client.monitor import MonitorTargetCreate
from app.services.client.monitor import (
    MonitorTargetService,
    build_monitor_trend_summary,
    is_abnormal_status,
    is_target_due,
)


def make_target(**overrides):
    now = datetime.now(timezone.utc)
    values = {
        "id": 1,
        "name": "本地健康检查",
        "target_url": "http://localhost:8001/api/v1/config/health",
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
    }
    values.update(overrides)
    return type("MonitorTargetLike", (), values)()


def make_task(**overrides):
    now = datetime.now(timezone.utc)
    values = {
        "id": 1,
        "monitor_target_id": 1,
        "target_url": "http://localhost:8001/api/v1/config/health",
        "overall_status": "healthy",
        "summary": "诊断完成：正常",
        "created_at": now,
        "updated_at": now,
    }
    values.update(overrides)
    return type("DiagnosisTaskLike", (), values)()


def test_target_without_last_checked_at_is_due():
    now = datetime.now(timezone.utc)

    assert is_target_due(make_target(last_checked_at=None), now) is True


def test_target_before_interval_is_not_due():
    now = datetime.now(timezone.utc)
    target = make_target(last_checked_at=now - timedelta(seconds=120))

    assert is_target_due(target, now) is False


def test_target_after_interval_is_due():
    now = datetime.now(timezone.utc)
    target = make_target(last_checked_at=now - timedelta(seconds=301))

    assert is_target_due(target, now) is True


def test_warning_unhealthy_and_unknown_are_abnormal_statuses():
    assert is_abnormal_status("healthy") is False
    assert is_abnormal_status("warning") is True
    assert is_abnormal_status("unhealthy") is True
    assert is_abnormal_status("unknown") is True
    assert is_abnormal_status(None) is True


def test_build_monitor_trend_summary_groups_tasks_by_window_and_target():
    now = datetime(2026, 8, 2, 14, 30, tzinfo=timezone.utc)
    target_a = make_target(id=1, name="本地健康检查", last_status="unhealthy", failure_count=2)
    target_b = make_target(id=2, name="外部站点检查", last_status="healthy", failure_count=0)
    tasks = [
        make_task(id=1, monitor_target_id=1, overall_status="healthy", created_at=now - timedelta(hours=1)),
        make_task(id=2, monitor_target_id=1, overall_status="unhealthy", created_at=now - timedelta(hours=1)),
        make_task(id=3, monitor_target_id=1, overall_status="warning", created_at=now - timedelta(hours=2)),
        make_task(id=4, monitor_target_id=2, overall_status="healthy", created_at=now - timedelta(hours=3)),
        make_task(id=5, monitor_target_id=2, overall_status="unhealthy", created_at=now - timedelta(hours=25)),
        make_task(id=6, monitor_target_id=None, overall_status="unhealthy", created_at=now - timedelta(hours=1)),
    ]

    result = build_monitor_trend_summary(
        targets=[target_a, target_b],
        tasks=tasks,
        now=now,
        hours=24,
        top_limit=3,
    )

    assert result["window_hours"] == 24
    assert result["total"] == 4
    assert result["healthy"] == 2
    assert result["warning"] == 1
    assert result["unhealthy"] == 1
    assert result["unknown"] == 0
    assert result["abnormal"] == 2
    assert result["abnormal_rate"] == 50.0
    assert result["top_unhealthy_targets"][0]["id"] == 1
    assert result["top_unhealthy_targets"][0]["abnormal_count"] == 2
    assert result["top_unhealthy_targets"][0]["failure_count"] == 2
    assert result["by_hour"][-2]["total"] == 2
    assert result["by_hour"][-2]["abnormal"] == 1


def test_build_monitor_trend_summary_excludes_archived_targets_by_default():
    now = datetime(2026, 8, 2, 14, 30, tzinfo=timezone.utc)
    active = make_target(id=1, name="当前目标", deleted_at=None)
    archived = make_target(id=2, name="已归档目标", deleted_at=now - timedelta(hours=1))
    tasks = [
        make_task(id=1, monitor_target_id=1, overall_status="unhealthy", created_at=now - timedelta(minutes=10)),
        make_task(id=2, monitor_target_id=2, overall_status="unhealthy", created_at=now - timedelta(minutes=5)),
    ]

    result = build_monitor_trend_summary(
        targets=[active, archived],
        tasks=tasks,
        now=now,
        hours=24,
    )

    assert result["total"] == 1
    assert result["abnormal"] == 1
    assert [item["id"] for item in result["top_unhealthy_targets"]] == [1]


class FakeScalarResult:
    def __init__(self, items):
        self.items = items

    def scalar_one_or_none(self):
        return self.items[0] if self.items else None

    def scalars(self):
        return self

    def all(self):
        return self.items


class FakeMonitorDbSession:
    def __init__(self, targets=None):
        self.targets = targets or []
        self.added = None
        self.deleted = None

    def add(self, model):
        self.added = model
        if model not in self.targets:
            self.targets.append(model)

    async def flush(self):
        if self.added and getattr(self.added, "id", None) is None:
            self.added.id = 1
        now = datetime.now(timezone.utc)
        if self.added and getattr(self.added, "created_at", None) is None:
            self.added.created_at = now
            self.added.updated_at = now

    async def refresh(self, model):
        return None

    async def delete(self, model):
        self.deleted = model
        if model in self.targets:
            self.targets.remove(model)

    async def execute(self, query):
        return FakeScalarResult(self.targets)

    async def scalar(self, query):
        return len(self.targets)


class FakeDiagnosisService:
    async def create_task_from_monitor(
        self,
        db,
        target_url,
        docker_service,
        monitor_target_id,
    ):
        now = datetime.now(timezone.utc)
        return type(
            "DiagnosisResponse",
            (),
            {
                "id": 9,
                "overall_status": "unhealthy",
                "created_at": now,
                "updated_at": now,
            },
        )()


@pytest.mark.anyio
async def test_create_target_persists_defaults():
    db = FakeMonitorDbSession()
    service = MonitorTargetService()

    response = await service.create_target(
        db,
        MonitorTargetCreate(
            name=" 本地健康检查 ",
            target_url="http://localhost:8001/api/v1/config/health",
            docker_service="app",
        ),
    )

    assert response.id == 1
    assert response.name == "本地健康检查"
    assert response.enabled is True
    assert response.interval_seconds == 300
    assert db.added.last_status == "unknown"


@pytest.mark.anyio
async def test_run_target_updates_monitor_state():
    target = make_target()
    db = FakeMonitorDbSession(targets=[target])
    service = MonitorTargetService(diagnosis=FakeDiagnosisService())

    response = await service.run_target(db, 1)

    assert response.id == 9
    assert target.last_diagnosis_task_id == 9
    assert target.last_status == "unhealthy"
    assert target.failure_count == 1
    assert target.last_checked_at is not None


@pytest.mark.anyio
async def test_run_due_targets_runs_only_due_targets():
    now = datetime.now(timezone.utc)
    due = make_target(id=1, last_checked_at=None)
    not_due = make_target(
        id=2,
        last_checked_at=now - timedelta(seconds=10),
        interval_seconds=300,
    )
    db = FakeMonitorDbSession(targets=[due, not_due])
    service = MonitorTargetService(diagnosis=FakeDiagnosisService())

    result = await service.run_due_targets(db, now=now)

    assert result["checked"] == 1
    assert result["skipped"] == 1
    assert due.last_diagnosis_task_id == 9
    assert not_due.last_diagnosis_task_id is None


@pytest.mark.anyio
async def test_get_statistics_groups_targets_by_status():
    db = FakeMonitorDbSession(
        targets=[
            make_target(id=1, last_status="healthy", enabled=True),
            make_target(id=2, last_status="unhealthy", enabled=True),
            make_target(id=3, last_status="unknown", enabled=False),
        ]
    )
    service = MonitorTargetService()

    result = await service.get_statistics(db)

    assert result["total"] == 3
    assert result["enabled"] == 2
    assert result["disabled"] == 1
    assert result["by_status"]["healthy"] == 1
    assert result["by_status"]["unhealthy"] == 1


@pytest.mark.anyio
async def test_delete_target_archives_instead_of_removing():
    target = make_target(id=1, enabled=True, deleted_at=None)
    db = FakeMonitorDbSession(targets=[target])
    service = MonitorTargetService()

    deleted = await service.delete_target(db, 1)

    assert deleted is True
    assert db.deleted is None
    assert target in db.targets
    assert target.enabled is False
    assert target.deleted_at is not None


@pytest.mark.anyio
async def test_restore_target_reactivates_archived_target():
    target = make_target(id=1, enabled=False, deleted_at=datetime.now(timezone.utc))
    db = FakeMonitorDbSession(targets=[target])
    service = MonitorTargetService()

    response = await service.restore_target(db, 1)

    assert response.id == 1
    assert target.enabled is True
    assert target.deleted_at is None
