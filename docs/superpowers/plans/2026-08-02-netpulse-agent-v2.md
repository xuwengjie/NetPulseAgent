# NetPulse Agent V2 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build NetPulse Agent V2: scheduled monitor targets that reuse V1 diagnosis, support manual runs, Celery Beat polling, target state updates, statistics, and `/client/netpulse` display.

**Architecture:** V2 adds `MonitorTarget` as the long-lived configuration object and keeps `DiagnosisTask` as the per-run result object. Manual and scheduled runs both call `DiagnosisService`, persist a `diagnosis_tasks` row with optional `monitor_target_id`, then update `monitor_targets` summary fields for fast list rendering. Celery Beat runs a fixed every-minute scanner instead of dynamically registering one Beat entry per target.

**Tech Stack:** FastAPI, SQLAlchemy async ORM, PostgreSQL, Alembic, Pydantic 2, Celery, Celery Beat, Redis broker, pytest, single-file HTML/CSS/JavaScript frontend.

## Global Constraints

- Use underscores for function and variable names.
- Use hyphens for routes and enum labels.
- Use modern, non-deprecated syntax when writing code.
- Use TIMESTAMPTZ type consistently for time fields in database design.
- Use Chinese for code comments and documentation where comments are needed.
- Always use `ApiResponse` from `app.schemas.response` for non-paginated API responses.
- Handle transactions in the service layer or API transaction context consistently with existing routes.
- Keep V1 manual diagnosis behavior backward compatible.
- Do not add new frontend build tooling.
- Do not add real email, webhook, PDF export, multi-user isolation, or real LLM orchestration in V2.

---

## File Structure

- Create `app/models/monitor.py`: `MonitorTarget` ORM model.
- Modify `app/models/diagnosis.py`: add nullable `monitor_target_id`.
- Create `migrations/versions/20260802_0002_add_monitor_targets.py`: create `monitor_targets`, add `diagnosis_tasks.monitor_target_id`, and indexes.
- Create `app/schemas/client/monitor.py`: monitor target create/update/response/statistics schemas.
- Create `tests/models/test_monitor_model.py`: model and column tests.
- Create `tests/schemas/test_monitor_schemas.py`: schema validation tests.
- Modify `app/services/client/diagnosis.py`: add monitor-aware diagnosis method while keeping `create_task` unchanged.
- Modify `app/schemas/client/diagnosis.py`: include optional `monitor_target_id` in responses.
- Modify `tests/services/client/test_diagnosis_service.py`: verify monitor-linked diagnosis persistence.
- Create `app/services/client/monitor.py`: CRUD, enable/disable, manual run, due-target scanning, state update, statistics.
- Create `tests/services/client/test_monitor_service.py`: service behavior tests with fake sessions and fake diagnosis service.
- Create `app/api/client/v1/monitor.py`: Client API routes for monitor targets.
- Modify `app/route/router_registry.py`: register monitor routes under `/api/v1/monitor-targets`.
- Modify `app/configs/client_swagger_config.py`: add `client-monitor` OpenAPI tag.
- Create `tests/api/client/test_monitor_api.py`: route registration tests.
- Create `app/schedule/jobs/monitor.py`: Celery task that scans due monitor targets.
- Modify `app/core/celery_app.py`: include monitor job module and configure every-minute Beat schedule.
- Create `tests/schedule/test_monitor_job.py`: Celery task import and scanner delegation tests.
- Modify `app/static/netpulse.html`: add monitor target management area.
- Modify `tests/api/client/test_netpulse_page.py`: verify page contains monitor UI markers.
- Modify `README.md`: document V2 run and API flow.
- Modify `docs/README.md`: link V2 design and plan.
- Modify `docs/interview/01-项目讲解材料.md`: add V2 interview explanation.
- Modify `docs/interview/02-问题与复盘材料.md`: add V2 design trade-offs.

---

### Task 1: Monitor Model And Migration

**Files:**
- Create: `app/models/monitor.py`
- Modify: `app/models/diagnosis.py`
- Create: `migrations/versions/20260802_0002_add_monitor_targets.py`
- Test: `tests/models/test_monitor_model.py`

**Interfaces:**
- Produces: `MonitorTarget`
- Produces table: `monitor_targets`
- Produces nullable column: `diagnosis_tasks.monitor_target_id`

- [ ] **Step 1: Write failing model tests**

Add `tests/models/test_monitor_model.py`:

```python
from app.models.diagnosis import DiagnosisTask
from app.models.monitor import MonitorTarget


def test_monitor_target_table_name_and_columns():
    columns = MonitorTarget.__table__.columns

    assert MonitorTarget.__tablename__ == "monitor_targets"
    assert "name" in columns
    assert "target_url" in columns
    assert "docker_service" in columns
    assert "enabled" in columns
    assert "interval_seconds" in columns
    assert "last_checked_at" in columns
    assert "last_diagnosis_task_id" in columns
    assert "last_status" in columns
    assert "failure_count" in columns


def test_monitor_target_defaults_are_defined():
    columns = MonitorTarget.__table__.columns

    assert columns["enabled"].default.arg is True
    assert columns["interval_seconds"].default.arg == 300
    assert columns["last_status"].default.arg == "unknown"
    assert columns["failure_count"].default.arg == 0


def test_diagnosis_task_has_monitor_target_id():
    columns = DiagnosisTask.__table__.columns

    assert "monitor_target_id" in columns
    assert columns["monitor_target_id"].nullable is True
```

- [ ] **Step 2: Run red tests**

Run:

```bash
python -m pytest tests/models/test_monitor_model.py -v
```

Expected: FAIL because `app.models.monitor` does not exist and `DiagnosisTask.monitor_target_id` is missing.

- [ ] **Step 3: Implement model**

Create `app/models/monitor.py`:

```python
from sqlalchemy import Boolean, Column, DateTime, Integer, String

from .base import BaseModel


class MonitorTarget(BaseModel):
    __tablename__ = "monitor_targets"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    name = Column(String(100), nullable=False, index=True)
    target_url = Column(String(2048), nullable=False, index=True)
    docker_service = Column(String(255), nullable=True, index=True)
    enabled = Column(Boolean, nullable=False, default=True, index=True)
    interval_seconds = Column(Integer, nullable=False, default=300)
    last_checked_at = Column(DateTime(timezone=True), nullable=True, index=True)
    last_diagnosis_task_id = Column(Integer, nullable=True, index=True)
    last_status = Column(String(50), nullable=False, default="unknown", index=True)
    failure_count = Column(Integer, nullable=False, default=0)
```

Modify `app/models/diagnosis.py`:

```python
from sqlalchemy import JSON, Column, Integer, String, Text

from .base import BaseModel


class DiagnosisTask(BaseModel):
    __tablename__ = "diagnosis_tasks"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    target_url = Column(String(2048), nullable=False, index=True)
    host = Column(String(255), nullable=False, index=True)
    port = Column(Integer, nullable=False)
    docker_service = Column(String(255), nullable=True, index=True)
    monitor_target_id = Column(Integer, nullable=True, index=True)
    status = Column(String(50), nullable=False, default="pending", index=True)
    overall_status = Column(String(50), nullable=False, default="unknown", index=True)
    summary = Column(String(500), nullable=True)
    agent_report = Column(Text, nullable=True)
    raw_results = Column(JSON, nullable=False, default=list)
    error_message = Column(Text, nullable=True)
```

- [ ] **Step 4: Add migration**

Create `migrations/versions/20260802_0002_add_monitor_targets.py`:

```python
"""add_monitor_targets

Revision ID: 20260802_0002
Revises: 20260729_0001
Create Date: 2026-08-02 10:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20260802_0002"
down_revision: Union[str, None] = "20260729_0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """创建巡检目标表，并给诊断任务增加巡检来源。"""
    op.create_table(
        "monitor_targets",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("target_url", sa.String(length=2048), nullable=False),
        sa.Column("docker_service", sa.String(length=255), nullable=True),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("interval_seconds", sa.Integer(), nullable=False),
        sa.Column("last_checked_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("last_diagnosis_task_id", sa.Integer(), nullable=True),
        sa.Column("last_status", sa.String(length=50), nullable=False),
        sa.Column("failure_count", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_monitor_targets_id"), "monitor_targets", ["id"])
    op.create_index(op.f("ix_monitor_targets_name"), "monitor_targets", ["name"])
    op.create_index(
        op.f("ix_monitor_targets_target_url"),
        "monitor_targets",
        ["target_url"],
    )
    op.create_index(
        op.f("ix_monitor_targets_docker_service"),
        "monitor_targets",
        ["docker_service"],
    )
    op.create_index(
        op.f("ix_monitor_targets_enabled"),
        "monitor_targets",
        ["enabled"],
    )
    op.create_index(
        op.f("ix_monitor_targets_last_checked_at"),
        "monitor_targets",
        ["last_checked_at"],
    )
    op.create_index(
        op.f("ix_monitor_targets_last_diagnosis_task_id"),
        "monitor_targets",
        ["last_diagnosis_task_id"],
    )
    op.create_index(
        op.f("ix_monitor_targets_last_status"),
        "monitor_targets",
        ["last_status"],
    )
    op.add_column(
        "diagnosis_tasks",
        sa.Column("monitor_target_id", sa.Integer(), nullable=True),
    )
    op.create_index(
        op.f("ix_diagnosis_tasks_monitor_target_id"),
        "diagnosis_tasks",
        ["monitor_target_id"],
    )


def downgrade() -> None:
    """回滚巡检目标表和诊断任务巡检来源字段。"""
    op.drop_index(op.f("ix_diagnosis_tasks_monitor_target_id"), "diagnosis_tasks")
    op.drop_column("diagnosis_tasks", "monitor_target_id")
    op.drop_index(op.f("ix_monitor_targets_last_status"), "monitor_targets")
    op.drop_index(op.f("ix_monitor_targets_last_diagnosis_task_id"), "monitor_targets")
    op.drop_index(op.f("ix_monitor_targets_last_checked_at"), "monitor_targets")
    op.drop_index(op.f("ix_monitor_targets_enabled"), "monitor_targets")
    op.drop_index(op.f("ix_monitor_targets_docker_service"), "monitor_targets")
    op.drop_index(op.f("ix_monitor_targets_target_url"), "monitor_targets")
    op.drop_index(op.f("ix_monitor_targets_name"), "monitor_targets")
    op.drop_index(op.f("ix_monitor_targets_id"), "monitor_targets")
    op.drop_table("monitor_targets")
```

- [ ] **Step 5: Run green tests**

Run:

```bash
python -m pytest tests/models/test_monitor_model.py -v
```

Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add app/models/monitor.py app/models/diagnosis.py migrations/versions/20260802_0002_add_monitor_targets.py tests/models/test_monitor_model.py
git commit -m "feat: add monitor target model"
```

---

### Task 2: Monitor Schemas

**Files:**
- Create: `app/schemas/client/monitor.py`
- Modify: `app/schemas/client/diagnosis.py`
- Test: `tests/schemas/test_monitor_schemas.py`
- Modify Test: `tests/schemas/test_diagnosis_schemas.py`

**Interfaces:**
- Produces: `MonitorTargetCreate`
- Produces: `MonitorTargetUpdate`
- Produces: `MonitorTargetResponse`
- Produces: `MonitorTargetStatisticsResponse`
- Extends: `DiagnosisTaskResponse.monitor_target_id: int | None`

- [ ] **Step 1: Write failing schema tests**

Create `tests/schemas/test_monitor_schemas.py`:

```python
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
        name="本地健康检查",
        target_url="http://localhost:8001/api/v1/config/health",
        docker_service=" app ",
        interval_seconds=300,
    )

    assert data.name == "本地健康检查"
    assert str(data.target_url) == "http://localhost:8001/api/v1/config/health"
    assert data.docker_service == "app"
    assert data.enabled is True


def test_monitor_create_rejects_short_interval():
    with pytest.raises(ValidationError):
        MonitorTargetCreate(
            name="本地健康检查",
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
            "name": "本地健康检查",
            "target_url": "http://localhost:8001/health",
            "docker_service": "app",
            "enabled": True,
            "interval_seconds": 300,
            "last_checked_at": None,
            "last_diagnosis_task_id": None,
            "last_status": "unknown",
            "failure_count": 0,
            "created_at": now,
            "updated_at": now,
        },
    )()

    response = MonitorTargetResponse.model_validate(model_like)

    assert response.id == 1
    assert response.last_status == "unknown"
```

Modify `tests/schemas/test_diagnosis_schemas.py` model-like object:

```python
"monitor_target_id": None,
```

Add assertion:

```python
assert response.monitor_target_id is None
```

- [ ] **Step 2: Run red tests**

Run:

```bash
python -m pytest tests/schemas/test_monitor_schemas.py tests/schemas/test_diagnosis_schemas.py -v
```

Expected: FAIL because monitor schemas do not exist and diagnosis response lacks `monitor_target_id`.

- [ ] **Step 3: Implement schemas**

Create `app/schemas/client/monitor.py`:

```python
from datetime import datetime
from typing import Optional

from pydantic import AnyHttpUrl, Field, field_validator

from app.schemas.base import BaseResponseSchema, BaseSchema


class MonitorTargetCreate(BaseSchema):
    name: str = Field(..., min_length=1, max_length=100, description="巡检目标名称")
    target_url: AnyHttpUrl = Field(..., description="需要巡检的 HTTP/HTTPS 地址")
    docker_service: Optional[str] = Field(None, description="可选 Docker Compose 服务名")
    enabled: bool = Field(True, description="是否启用巡检")
    interval_seconds: int = Field(
        300,
        ge=60,
        le=86400,
        description="巡检间隔，单位秒",
    )

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("巡检目标名称不能为空")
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
            raise ValueError("巡检目标名称不能为空")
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


class MonitorTargetStatisticsResponse(BaseSchema):
    total: int
    enabled: int
    disabled: int
    by_status: dict[str, int]
    recent_unhealthy_targets: list[MonitorTargetResponse]
```

Modify `app/schemas/client/diagnosis.py`:

```python
class DiagnosisTaskResponse(BaseResponseSchema):
    target_url: str
    host: str
    port: int
    docker_service: Optional[str] = None
    monitor_target_id: Optional[int] = None
    status: str
    overall_status: str
    summary: Optional[str] = None
    agent_report: Optional[str] = None
    raw_results: list[dict[str, Any]]
    error_message: Optional[str] = None
    created_at: datetime
    updated_at: datetime
```

- [ ] **Step 4: Run green tests**

Run:

```bash
python -m pytest tests/schemas/test_monitor_schemas.py tests/schemas/test_diagnosis_schemas.py -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add app/schemas/client/monitor.py app/schemas/client/diagnosis.py tests/schemas/test_monitor_schemas.py tests/schemas/test_diagnosis_schemas.py
git commit -m "feat: add monitor target schemas"
```

---

### Task 3: Diagnosis Service Monitor Link

**Files:**
- Modify: `app/services/client/diagnosis.py`
- Test: `tests/services/client/test_diagnosis_service.py`

**Interfaces:**
- Produces: `DiagnosisService.create_task_from_monitor(db, target_url: str, docker_service: str | None, monitor_target_id: int) -> DiagnosisTaskResponse`
- Keeps: `DiagnosisService.create_task(db, task_data: DiagnosisTaskCreate) -> DiagnosisTaskResponse`

- [ ] **Step 1: Write failing service test**

Add to `tests/services/client/test_diagnosis_service.py`:

```python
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
```

- [ ] **Step 2: Run red test**

Run:

```bash
python -m pytest tests/services/client/test_diagnosis_service.py::test_create_task_from_monitor_persists_monitor_target_id -v
```

Expected: FAIL because `create_task_from_monitor` does not exist.

- [ ] **Step 3: Refactor diagnosis creation**

Modify `app/services/client/diagnosis.py`:

```python
    async def create_task(
        self,
        db: AsyncSession,
        task_data: DiagnosisTaskCreate,
    ) -> DiagnosisTaskResponse:
        return await self._create_task_record(
            db=db,
            target_url=str(task_data.target_url),
            docker_service=task_data.docker_service,
            monitor_target_id=None,
        )

    async def create_task_from_monitor(
        self,
        db: AsyncSession,
        target_url: str,
        docker_service: str | None,
        monitor_target_id: int,
    ) -> DiagnosisTaskResponse:
        return await self._create_task_record(
            db=db,
            target_url=target_url,
            docker_service=docker_service,
            monitor_target_id=monitor_target_id,
        )

    async def _create_task_record(
        self,
        db: AsyncSession,
        target_url: str,
        docker_service: str | None,
        monitor_target_id: int | None,
    ) -> DiagnosisTaskResponse:
        target, results = await run_in_threadpool(
            self.tool_runner.run_all,
            target_url,
            docker_service,
        )
        overall_status = determine_overall_status(results)
        agent_report = self.report_service.generate_report(
            target_url=target_url,
            overall_status=overall_status,
            results=results,
        )
        diagnosis_task = DiagnosisTask(
            target_url=target_url,
            host=target.host,
            port=target.port,
            docker_service=docker_service,
            monitor_target_id=monitor_target_id,
            status="success",
            overall_status=overall_status,
            summary=self._build_summary(overall_status),
            agent_report=agent_report,
            raw_results=[result.to_dict() for result in results],
            error_message=None,
        )

        db.add(diagnosis_task)
        await db.flush()
        await db.refresh(diagnosis_task)

        return DiagnosisTaskResponse.model_validate(diagnosis_task)
```

- [ ] **Step 4: Run green tests**

Run:

```bash
python -m pytest tests/services/client/test_diagnosis_service.py tests/schemas/test_diagnosis_schemas.py -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add app/services/client/diagnosis.py tests/services/client/test_diagnosis_service.py
git commit -m "feat: link diagnosis tasks to monitor targets"
```

---

### Task 4: Monitor Target Service

**Files:**
- Create: `app/services/client/monitor.py`
- Test: `tests/services/client/test_monitor_service.py`

**Interfaces:**
- Produces: `MonitorTargetService.create_target(db, data) -> MonitorTargetResponse`
- Produces: `MonitorTargetService.get_target(db, target_id) -> MonitorTargetResponse | None`
- Produces: `MonitorTargetService.get_targets_query(enabled=None, last_status=None, name=None)`
- Produces: `MonitorTargetService.update_target(db, target_id, data) -> MonitorTargetResponse | None`
- Produces: `MonitorTargetService.delete_target(db, target_id) -> bool`
- Produces: `MonitorTargetService.set_enabled(db, target_id, enabled) -> MonitorTargetResponse | None`
- Produces: `MonitorTargetService.run_target(db, target_id) -> DiagnosisTaskResponse | None`
- Produces: `MonitorTargetService.find_due_targets_query(now) -> Select`
- Produces: `MonitorTargetService.run_due_targets(db, now) -> dict`
- Produces: `MonitorTargetService.get_statistics(db) -> dict`
- Produces: `is_target_due(target, now) -> bool`

- [ ] **Step 1: Write failing due-check tests**

Create `tests/services/client/test_monitor_service.py`:

```python
from datetime import datetime, timedelta, timezone

import pytest

from app.schemas.client.monitor import MonitorTargetCreate, MonitorTargetUpdate
from app.services.client.monitor import MonitorTargetService, is_target_due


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
        "created_at": now,
        "updated_at": now,
    }
    values.update(overrides)
    return type("MonitorTargetLike", (), values)()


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
```

- [ ] **Step 2: Run red due-check tests**

Run:

```bash
python -m pytest tests/services/client/test_monitor_service.py::test_target_without_last_checked_at_is_due -v
```

Expected: FAIL because `app.services.client.monitor` does not exist.

- [ ] **Step 3: Implement due helper and service skeleton**

Create `app/services/client/monitor.py`:

```python
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.monitor import MonitorTarget
from app.schemas.client.diagnosis import DiagnosisTaskResponse
from app.schemas.client.monitor import (
    MonitorTargetCreate,
    MonitorTargetResponse,
    MonitorTargetUpdate,
)
from app.services.client.diagnosis import DiagnosisService, diagnosis_service
from app.services.common.diagnostic_tools import validate_docker_service_name


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def is_target_due(target: MonitorTarget, now: datetime) -> bool:
    if not target.enabled:
        return False
    if target.last_checked_at is None:
        return True
    return (now - target.last_checked_at).total_seconds() >= target.interval_seconds


class MonitorTargetService:
    def __init__(self, diagnosis: DiagnosisService | None = None):
        self.diagnosis = diagnosis or diagnosis_service
```

- [ ] **Step 4: Write failing CRUD and run tests**

Append to `tests/services/client/test_monitor_service.py`:

```python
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
    async def create_task_from_monitor(self, db, target_url, docker_service, monitor_target_id):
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
```

- [ ] **Step 5: Implement CRUD and state update methods**

Add methods to `MonitorTargetService`:

```python
    async def create_target(
        self,
        db: AsyncSession,
        data: MonitorTargetCreate,
    ) -> MonitorTargetResponse:
        docker_service = validate_docker_service_name(data.docker_service)
        target = MonitorTarget(
            name=data.name,
            target_url=str(data.target_url),
            docker_service=docker_service,
            enabled=data.enabled,
            interval_seconds=data.interval_seconds,
            last_status="unknown",
            failure_count=0,
        )
        db.add(target)
        await db.flush()
        await db.refresh(target)
        return MonitorTargetResponse.model_validate(target)

    async def get_target_model(
        self,
        db: AsyncSession,
        target_id: int,
    ) -> MonitorTarget | None:
        result = await db.execute(
            select(MonitorTarget).where(MonitorTarget.id == target_id)
        )
        return result.scalar_one_or_none()

    async def get_target(
        self,
        db: AsyncSession,
        target_id: int,
    ) -> MonitorTargetResponse | None:
        target = await self.get_target_model(db, target_id)
        if not target:
            return None
        return MonitorTargetResponse.model_validate(target)

    @staticmethod
    async def get_targets_query(
        enabled: bool | None = None,
        last_status: str | None = None,
        name: str | None = None,
    ):
        query = select(MonitorTarget)
        if enabled is not None:
            query = query.where(MonitorTarget.enabled == enabled)
        if last_status:
            query = query.where(MonitorTarget.last_status == last_status)
        if name:
            query = query.where(MonitorTarget.name.ilike(f"%{name}%"))
        return query.order_by(MonitorTarget.created_at.desc())

    async def update_target(
        self,
        db: AsyncSession,
        target_id: int,
        data: MonitorTargetUpdate,
    ) -> MonitorTargetResponse | None:
        target = await self.get_target_model(db, target_id)
        if not target:
            return None

        updates = data.model_dump(exclude_unset=True)
        if "target_url" in updates and updates["target_url"] is not None:
            updates["target_url"] = str(updates["target_url"])
        if "docker_service" in updates:
            updates["docker_service"] = validate_docker_service_name(
                updates["docker_service"]
            )

        for field, value in updates.items():
            setattr(target, field, value)

        await db.flush()
        await db.refresh(target)
        return MonitorTargetResponse.model_validate(target)

    async def delete_target(self, db: AsyncSession, target_id: int) -> bool:
        target = await self.get_target_model(db, target_id)
        if not target:
            return False
        await db.delete(target)
        await db.flush()
        return True

    async def set_enabled(
        self,
        db: AsyncSession,
        target_id: int,
        enabled: bool,
    ) -> MonitorTargetResponse | None:
        target = await self.get_target_model(db, target_id)
        if not target:
            return None
        target.enabled = enabled
        await db.flush()
        await db.refresh(target)
        return MonitorTargetResponse.model_validate(target)

    async def run_target(
        self,
        db: AsyncSession,
        target_id: int,
    ) -> DiagnosisTaskResponse | None:
        target = await self.get_target_model(db, target_id)
        if not target:
            return None

        diagnosis = await self.diagnosis.create_task_from_monitor(
            db=db,
            target_url=target.target_url,
            docker_service=target.docker_service,
            monitor_target_id=target.id,
        )
        self._apply_diagnosis_result(target, diagnosis)
        await db.flush()
        await db.refresh(target)
        return diagnosis

    @staticmethod
    def _apply_diagnosis_result(
        target: MonitorTarget,
        diagnosis: DiagnosisTaskResponse,
    ) -> None:
        target.last_checked_at = utc_now()
        target.last_diagnosis_task_id = diagnosis.id
        target.last_status = diagnosis.overall_status
        if diagnosis.overall_status == "healthy":
            target.failure_count = 0
        else:
            target.failure_count = (target.failure_count or 0) + 1
```

- [ ] **Step 6: Write failing statistics and due-run tests**

Append:

```python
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
```

- [ ] **Step 7: Implement due-run and statistics**

Add:

```python
    @staticmethod
    async def find_due_targets_query(now: datetime):
        return (
            select(MonitorTarget)
            .where(MonitorTarget.enabled.is_(True))
            .order_by(MonitorTarget.last_checked_at.asc().nullsfirst())
        )

    async def run_due_targets(
        self,
        db: AsyncSession,
        now: datetime | None = None,
    ) -> dict:
        current_time = now or utc_now()
        result = await db.execute(select(MonitorTarget).where(MonitorTarget.enabled.is_(True)))
        targets = result.scalars().all()
        checked = 0
        skipped = 0
        failed = 0

        for target in targets:
            if not is_target_due(target, current_time):
                skipped += 1
                continue
            try:
                await self.run_target(db, target.id)
                checked += 1
            except Exception:
                failed += 1

        return {"checked": checked, "skipped": skipped, "failed": failed}

    async def get_statistics(self, db: AsyncSession) -> dict:
        result = await db.execute(select(MonitorTarget))
        targets = result.scalars().all()
        by_status = {"healthy": 0, "warning": 0, "unhealthy": 0, "unknown": 0}
        enabled = 0
        recent_unhealthy_targets = []

        for target in targets:
            if target.enabled:
                enabled += 1
            status = target.last_status or "unknown"
            by_status[status] = by_status.get(status, 0) + 1
            if status in {"warning", "unhealthy", "unknown"}:
                recent_unhealthy_targets.append(target)

        recent_unhealthy_targets = sorted(
            recent_unhealthy_targets,
            key=lambda item: item.failure_count or 0,
            reverse=True,
        )[:5]

        return {
            "total": len(targets),
            "enabled": enabled,
            "disabled": len(targets) - enabled,
            "by_status": by_status,
            "recent_unhealthy_targets": [
                MonitorTargetResponse.model_validate(target)
                for target in recent_unhealthy_targets
            ],
        }
```

The Python-level `run_due_targets` is the source of truth for V2 due-time filtering. The query only limits the scan to enabled targets so the implementation stays database-portable and easy to explain.

- [ ] **Step 8: Run green tests**

Run:

```bash
python -m pytest tests/services/client/test_monitor_service.py -v
```

Expected: PASS.

- [ ] **Step 9: Commit**

```bash
git add app/services/client/monitor.py tests/services/client/test_monitor_service.py
git commit -m "feat: add monitor target service"
```

---

### Task 5: Monitor Client API

**Files:**
- Create: `app/api/client/v1/monitor.py`
- Modify: `app/route/router_registry.py`
- Modify: `app/configs/client_swagger_config.py`
- Test: `tests/api/client/test_monitor_api.py`

**Interfaces:**
- Produces route prefix: `/api/v1/monitor-targets`
- Produces endpoints: list, create, detail, update, delete, run, enable, disable, statistics

- [ ] **Step 1: Write failing route registration test**

Create `tests/api/client/test_monitor_api.py`:

```python
from app.route.route import create_app


def test_client_monitor_routes_are_registered():
    app = create_app()
    paths = {route.path for route in app.routes}

    assert "/api/v1/monitor-targets" in paths
    assert "/api/v1/monitor-targets/{target_id}" in paths
    assert "/api/v1/monitor-targets/{target_id}/run" in paths
    assert "/api/v1/monitor-targets/{target_id}/enable" in paths
    assert "/api/v1/monitor-targets/{target_id}/disable" in paths
    assert "/api/v1/monitor-targets/statistics" in paths
```

- [ ] **Step 2: Run red test**

Run:

```bash
python -m pytest tests/api/client/test_monitor_api.py -v
```

Expected: FAIL because monitor routes are not registered.

- [ ] **Step 3: Implement API routes**

Create `app/api/client/v1/monitor.py`:

```python
from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db, transaction
from app.exceptions.http_exceptions import APIException
from app.schemas.client.monitor import (
    MonitorTargetCreate,
    MonitorTargetResponse,
    MonitorTargetUpdate,
)
from app.schemas.paginator import Paginator
from app.schemas.response import ApiResponse
from app.services.client.monitor import monitor_target_service

router = APIRouter()


@router.post("", response_model=MonitorTargetResponse)
async def create_monitor_target(
    target_data: MonitorTargetCreate,
    db: AsyncSession = Depends(get_db),
):
    """创建巡检目标"""
    try:
        async with transaction(db):
            result = await monitor_target_service.create_target(db, target_data)
            return ApiResponse.success(data=result)
    except ValueError as exc:
        raise APIException(status_code=status.HTTP_400_BAD_REQUEST, message=str(exc))


@router.get("/statistics")
async def get_monitor_statistics(db: AsyncSession = Depends(get_db)):
    """获取巡检目标统计"""
    result = await monitor_target_service.get_statistics(db)
    return ApiResponse.success(data=result)


@router.get("")
async def list_monitor_targets(
    page: int = 1,
    per_page: int = 10,
    enabled: bool | None = None,
    last_status: str | None = None,
    name: str | None = None,
    db: AsyncSession = Depends(get_db),
):
    """查询巡检目标列表"""
    query = await monitor_target_service.get_targets_query(
        enabled=enabled,
        last_status=last_status,
        name=name,
    )
    paginator = Paginator(query, db)
    result = await paginator.paginate(page, per_page)
    result = result.map(MonitorTargetResponse)
    return result.response()


@router.get("/{target_id}", response_model=MonitorTargetResponse)
async def get_monitor_target(
    target_id: int,
    db: AsyncSession = Depends(get_db),
):
    """获取巡检目标详情"""
    result = await monitor_target_service.get_target(db, target_id)
    if not result:
        raise APIException(
            status_code=status.HTTP_404_NOT_FOUND,
            message="Monitor target not found",
        )
    return ApiResponse.success(data=result)


@router.put("/{target_id}", response_model=MonitorTargetResponse)
async def update_monitor_target(
    target_id: int,
    target_data: MonitorTargetUpdate,
    db: AsyncSession = Depends(get_db),
):
    """更新巡检目标"""
    try:
        async with transaction(db):
            result = await monitor_target_service.update_target(
                db,
                target_id,
                target_data,
            )
            if not result:
                raise APIException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    message="Monitor target not found",
                )
            return ApiResponse.success(data=result)
    except ValueError as exc:
        raise APIException(status_code=status.HTTP_400_BAD_REQUEST, message=str(exc))


@router.delete("/{target_id}")
async def delete_monitor_target(
    target_id: int,
    db: AsyncSession = Depends(get_db),
):
    """删除巡检目标"""
    async with transaction(db):
        deleted = await monitor_target_service.delete_target(db, target_id)
        if not deleted:
            raise APIException(
                status_code=status.HTTP_404_NOT_FOUND,
                message="Monitor target not found",
            )
        return ApiResponse.success(data={"deleted": True})


@router.post("/{target_id}/run")
async def run_monitor_target(
    target_id: int,
    db: AsyncSession = Depends(get_db),
):
    """手动运行巡检目标"""
    async with transaction(db):
        result = await monitor_target_service.run_target(db, target_id)
        if not result:
            raise APIException(
                status_code=status.HTTP_404_NOT_FOUND,
                message="Monitor target not found",
            )
        return ApiResponse.success(data=result)


@router.post("/{target_id}/enable", response_model=MonitorTargetResponse)
async def enable_monitor_target(
    target_id: int,
    db: AsyncSession = Depends(get_db),
):
    """启用巡检目标"""
    async with transaction(db):
        result = await monitor_target_service.set_enabled(db, target_id, True)
        if not result:
            raise APIException(
                status_code=status.HTTP_404_NOT_FOUND,
                message="Monitor target not found",
            )
        return ApiResponse.success(data=result)


@router.post("/{target_id}/disable", response_model=MonitorTargetResponse)
async def disable_monitor_target(
    target_id: int,
    db: AsyncSession = Depends(get_db),
):
    """停用巡检目标"""
    async with transaction(db):
        result = await monitor_target_service.set_enabled(db, target_id, False)
        if not result:
            raise APIException(
                status_code=status.HTTP_404_NOT_FOUND,
                message="Monitor target not found",
            )
        return ApiResponse.success(data=result)
```

- [ ] **Step 4: Register routes and Swagger tag**

Modify `app/route/router_registry.py` CLIENT_ROUTES:

```python
    RouteConfig(
        module_path="app.api.client.v1.monitor",
        prefix=f"{settings.API_V1_STR}/monitor-targets",
        tags=["client-monitor"],
    ),
```

Modify `app/configs/client_swagger_config.py` CLIENT_OPENAPI_TAGS:

```python
    {
        "name": "client-monitor",
        "description": "客户端巡检目标接口",
        "externalDocs": {
            "description": "巡检目标说明",
            "url": "https://fastapi.tiangolo.com/",
        },
    },
```

- [ ] **Step 5: Run green tests**

Run:

```bash
python -m pytest tests/api/client/test_monitor_api.py -v
```

Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add app/api/client/v1/monitor.py app/route/router_registry.py app/configs/client_swagger_config.py tests/api/client/test_monitor_api.py
git commit -m "feat: expose monitor target api"
```

---

### Task 6: Celery Scheduled Monitor Scan

**Files:**
- Create: `app/schedule/jobs/monitor.py`
- Modify: `app/core/celery_app.py`
- Test: `tests/schedule/test_monitor_job.py`

**Interfaces:**
- Produces Celery task: `app.schedule.jobs.monitor.execute_due_monitor_targets`
- Uses: `create_scheduler_engine()`
- Uses: `create_scheduler_session_factory(engine)`
- Uses: `monitor_target_service.run_due_targets(db)`

- [ ] **Step 1: Write failing Celery job test**

Create `tests/schedule/test_monitor_job.py`:

```python
from app.core.celery_app import celery_app


def test_monitor_job_is_included_in_celery_app():
    assert "app.schedule.jobs.monitor" in celery_app.conf.include


def test_monitor_job_is_registered_in_beat_schedule():
    schedule = celery_app.conf.beat_schedule

    assert "netpulse-monitor-scan-every-minute" in schedule
    assert (
        schedule["netpulse-monitor-scan-every-minute"]["task"]
        == "app.schedule.jobs.monitor.execute_due_monitor_targets"
    )
```

- [ ] **Step 2: Run red test**

Run:

```bash
python -m pytest tests/schedule/test_monitor_job.py -v
```

Expected: FAIL because the monitor job is not included or scheduled.

- [ ] **Step 3: Implement Celery job**

Create `app/schedule/jobs/monitor.py`:

```python
import asyncio
import logging

from celery import shared_task

from app.db.base import create_scheduler_engine, create_scheduler_session_factory
from app.services.client.monitor import monitor_target_service

logger = logging.getLogger(__name__)


async def _run_due_monitor_targets_async() -> dict:
    scheduler_engine = create_scheduler_engine()
    session_factory = create_scheduler_session_factory(scheduler_engine)

    try:
        async with session_factory() as db:
            result = await monitor_target_service.run_due_targets(db)
            await db.commit()
            return result
    except Exception:
        logger.exception("执行巡检目标扫描失败")
        raise
    finally:
        await scheduler_engine.dispose()


@shared_task(name="app.schedule.jobs.monitor.execute_due_monitor_targets")
def execute_due_monitor_targets():
    """扫描并执行到期巡检目标。"""
    return asyncio.run(_run_due_monitor_targets_async())
```

- [ ] **Step 4: Register Celery include and Beat schedule**

Modify `app/core/celery_app.py` include:

```python
include=[
    "app.schedule.celery_job",
    "app.schedule.jobs.demo",
    "app.schedule.jobs.monitor",
]
```

Modify beat schedule:

```python
celery_app.conf.beat_schedule = {
    "netpulse-monitor-scan-every-minute": {
        "task": "app.schedule.jobs.monitor.execute_due_monitor_targets",
        "schedule": 60.0,
        "options": {"queue": "scheduled_tasks"},
    },
}
```

- [ ] **Step 5: Run green tests**

Run:

```bash
python -m pytest tests/schedule/test_monitor_job.py -v
```

Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add app/schedule/jobs/monitor.py app/core/celery_app.py tests/schedule/test_monitor_job.py
git commit -m "feat: schedule monitor target scans"
```

---

### Task 7: Frontend And Documentation

**Files:**
- Modify: `app/static/netpulse.html`
- Modify: `tests/api/client/test_netpulse_page.py`
- Modify: `README.md`
- Modify: `docs/README.md`
- Modify: `docs/interview/01-项目讲解材料.md`
- Modify: `docs/interview/02-问题与复盘材料.md`

**Interfaces:**
- Keeps page route: `/client/netpulse`
- Adds frontend API calls to `/api/v1/monitor-targets`
- Adds visible UI marker: `巡检目标`

- [ ] **Step 1: Write failing frontend marker test**

Modify `tests/api/client/test_netpulse_page.py`:

```python
from pathlib import Path

from app.route.route import create_app


def test_netpulse_page_route_is_registered():
    app = create_app()
    paths = {route.path for route in app.routes}

    assert "/client/netpulse" in paths


def test_netpulse_page_contains_monitor_target_section():
    html_path = Path("app/static/netpulse.html")
    content = html_path.read_text(encoding="utf-8")

    assert "巡检目标" in content
    assert "/api/v1/monitor-targets" in content
    assert "runMonitorTarget" in content
```

- [ ] **Step 2: Run red test**

Run:

```bash
python -m pytest tests/api/client/test_netpulse_page.py -v
```

Expected: FAIL because the page does not contain the monitor target section.

- [ ] **Step 3: Update `app/static/netpulse.html`**

Add a monitor section near the existing diagnosis form:

```html
<section class="panel monitor-panel">
  <div class="section-heading">
    <div>
      <p class="eyebrow">V2 Monitor</p>
      <h2>巡检目标</h2>
    </div>
    <button class="icon-button" type="button" onclick="loadMonitorTargets()" title="刷新巡检目标">刷新</button>
  </div>

  <form class="monitor-form" onsubmit="createMonitorTarget(event)">
    <input id="monitorName" type="text" placeholder="目标名称" required />
    <input id="monitorUrl" type="url" placeholder="http://localhost:8001/api/v1/config/health" required />
    <input id="monitorService" type="text" placeholder="Docker 服务名，可选" />
    <input id="monitorInterval" type="number" min="60" max="86400" value="300" />
    <label class="toggle-line">
      <input id="monitorEnabled" type="checkbox" checked />
      <span>启用</span>
    </label>
    <button type="submit">创建</button>
  </form>

  <div id="monitorStats" class="monitor-stats"></div>
  <div id="monitorList" class="monitor-list"></div>
</section>
```

Add JavaScript functions:

```javascript
const monitorApi = "/api/v1/monitor-targets";

async function loadMonitorTargets() {
  const [listResponse, statsResponse] = await Promise.all([
    fetch(`${monitorApi}?page=1&per_page=20`),
    fetch(`${monitorApi}/statistics`)
  ]);
  const listPayload = await listResponse.json();
  const statsPayload = await statsResponse.json();
  renderMonitorStats(statsPayload.data);
  renderMonitorTargets(listPayload.data.items || []);
}

async function createMonitorTarget(event) {
  event.preventDefault();
  const payload = {
    name: document.getElementById("monitorName").value,
    target_url: document.getElementById("monitorUrl").value,
    docker_service: document.getElementById("monitorService").value || null,
    enabled: document.getElementById("monitorEnabled").checked,
    interval_seconds: Number(document.getElementById("monitorInterval").value)
  };
  await fetch(monitorApi, {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify(payload)
  });
  await loadMonitorTargets();
}

async function runMonitorTarget(targetId) {
  await fetch(`${monitorApi}/${targetId}/run`, {method: "POST"});
  await loadMonitorTargets();
}

async function toggleMonitorTarget(targetId, enabled) {
  const action = enabled ? "disable" : "enable";
  await fetch(`${monitorApi}/${targetId}/${action}`, {method: "POST"});
  await loadMonitorTargets();
}

async function deleteMonitorTarget(targetId) {
  await fetch(`${monitorApi}/${targetId}`, {method: "DELETE"});
  await loadMonitorTargets();
}
```

Use existing page styling patterns. Keep fixed dimensions for action buttons so list rows do not shift.

- [ ] **Step 4: Update docs**

Update `README.md` V2 section:

```markdown
### V2：定时巡检

已实现：

- 巡检目标配置。
- 手动触发巡检。
- Celery Beat 每分钟扫描到期目标。
- 巡检目标最近状态、连续失败次数和统计概览。
- `/client/netpulse` 巡检目标管理区域。
```

Update `docs/README.md` to link:

```markdown
- [V2 定时巡检设计](superpowers/specs/2026-08-02-netpulse-agent-v2-design.md)
- [V2 实施计划](superpowers/plans/2026-08-02-netpulse-agent-v2.md)
```

Update interview docs with the V2 talking point:

```markdown
V2 的关键不是简单加一个定时器，而是把“单次诊断任务”抽象成“巡检目标配置 + 诊断历史记录”。巡检目标保存长期状态，诊断任务保存每一次执行证据。
```

- [ ] **Step 5: Run green tests**

Run:

```bash
python -m pytest tests/api/client/test_netpulse_page.py -v
```

Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add app/static/netpulse.html tests/api/client/test_netpulse_page.py README.md docs/README.md docs/interview/01-项目讲解材料.md docs/interview/02-问题与复盘材料.md
git commit -m "feat: add monitor targets to netpulse console"
```

---

### Task 8: Final Verification

**Files:**
- Verify all V2 files from previous tasks.

**Interfaces:**
- Verifies API, migrations, Celery, frontend, and tests.

- [ ] **Step 1: Run focused V2 tests**

Run:

```bash
python -m pytest \
  tests/models/test_monitor_model.py \
  tests/schemas/test_monitor_schemas.py \
  tests/services/client/test_diagnosis_service.py \
  tests/services/client/test_monitor_service.py \
  tests/api/client/test_monitor_api.py \
  tests/schedule/test_monitor_job.py \
  tests/api/client/test_netpulse_page.py \
  -v
```

Expected: PASS.

- [ ] **Step 2: Run existing V1 diagnosis tests**

Run:

```bash
python -m pytest \
  tests/services/common/test_diagnostic_tools.py \
  tests/services/common/test_agent_report.py \
  tests/api/client/test_diagnosis_api.py \
  tests/api/backoffice/test_diagnosis_api.py \
  tests/services/client/test_diagnosis_service.py \
  -v
```

Expected: PASS.

- [ ] **Step 3: Rebuild and migrate in Ubuntu Docker**

Run in Ubuntu VM:

```bash
cd /mnt/hgfs/agent/NetPulseAgentGitHub
docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d --build
docker compose -f docker-compose.yml -f docker-compose.dev.yml exec app alembic upgrade head
```

Expected: app, redis, postgres, celery-worker, and celery-beat are running.

- [ ] **Step 4: Create monitor target by API**

Run:

```bash
curl -X POST http://localhost:8001/api/v1/monitor-targets \
  -H "Content-Type: application/json" \
  -d '{"name":"本地健康检查","target_url":"http://localhost:8001/api/v1/config/health","docker_service":"app","enabled":true,"interval_seconds":60}'
```

Expected: response `code` is `200`, `data.id` exists, `data.last_status` is `unknown`.

- [ ] **Step 5: Manually run monitor target**

Replace `1` with the returned target ID:

```bash
curl -X POST http://localhost:8001/api/v1/monitor-targets/1/run
```

Expected: response `code` is `200`, `data.monitor_target_id` equals the target ID, and `data.agent_report` contains Chinese diagnosis text.

- [ ] **Step 6: Check statistics**

Run:

```bash
curl http://localhost:8001/api/v1/monitor-targets/statistics
```

Expected: response includes `total`, `enabled`, `disabled`, `by_status`, and `recent_unhealthy_targets`.

- [ ] **Step 7: Check Celery logs**

Run:

```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml logs celery-beat --tail 80
docker compose -f docker-compose.yml -f docker-compose.dev.yml logs celery-worker --tail 120
```

Expected: Beat sends `app.schedule.jobs.monitor.execute_due_monitor_targets`; worker executes it without stack traces.

- [ ] **Step 8: Open frontend**

Visit:

```text
http://Ubuntu_IP:8001/client/netpulse
```

Expected: the page shows both V1 manual diagnosis and V2 monitor target management. Creating, refreshing, running, enabling, disabling, and deleting a monitor target works.

- [ ] **Step 9: Commit final verification notes if docs changed**

If verification updates docs or README, commit:

```bash
git add README.md docs/README.md docs/interview/01-项目讲解材料.md docs/interview/02-问题与复盘材料.md
git commit -m "docs: update netpulse v2 verification notes"
```

If no files changed, do not create an empty commit.

---

## Self-Review

- Spec coverage: The plan covers monitor target configuration, manual run, Celery Beat scheduled scan, state updates, statistics, frontend display, docs, and V1 backward compatibility.
- Scope check: Email alerts, report export, real LLM orchestration, multi-user permissions, cross-host probes, and complex charts are intentionally excluded from V2.
- Type consistency: `monitor_target_id`, `MonitorTargetCreate`, `MonitorTargetUpdate`, `MonitorTargetResponse`, `MonitorTargetService`, and `execute_due_monitor_targets` are named consistently across tasks.
- Testing coverage: Each production behavior has a focused test before implementation, plus final Docker verification commands.
