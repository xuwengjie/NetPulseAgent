# NetPulse Agent V3 Implementation Plan

> **Execution mode:** Inline Execution. V3 is implemented step by step in the current session/worktree to keep context continuous. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build V3 Agent 自主规划能力: natural-language diagnosis input, safe tool planning, multi-turn follow-up, and optional real LLM report generation.

**Architecture:** V3 adds a lightweight Agent layer beside the existing V1 diagnosis and V2 monitor layers. `AgentPlanner` converts natural language into a safe `AgentPlan`; `AgentOrchestratorService` persists conversations, decides whether to ask follow-up questions, triggers `DiagnosisService`, and calls `LLMProvider` for final reports. Existing diagnostic tools remain the only execution path.

**Tech Stack:** FastAPI, SQLAlchemy Async ORM, Alembic, PostgreSQL, Pydantic, Starlette threadpool, Python standard library HTTP client, Docker Engine socket integration, HTML/CSS/JavaScript, pytest.

**Current status:** V3 foundation is implemented through Agent sessions, rule Planner, LLM Provider fallback, selected diagnostic tools, Agent API, and the `/client/netpulse` Agent chat panel. Ubuntu Docker runtime still needs `alembic upgrade head` after pulling this version because V3 adds `agent_sessions`, `agent_messages`, and `diagnosis_tasks.agent_session_id`.

## Global Constraints

- V3 uses lightweight Agent sessions, not a ticketing system.
- Agent must not execute arbitrary Shell commands.
- Agent may only call whitelisted tools: `dns_lookup`, `ping_check`, `tcp_check`, `http_check`, `docker_status`, `docker_logs`.
- URL input must remain limited to `http` and `https`.
- Docker service names must reuse the existing safe-character validator.
- LLM access must be provider-based: default `rule`, optional `openai_compatible`.
- The project must remain runnable without an LLM API key.
- Existing V1 manual diagnosis and V2 monitor diagnosis behavior must not regress.
- Frontend remains the existing single-file `/client/netpulse` console with no build step.
- Transactions stay in service/API boundaries following the existing scaffold style; do not create hidden global database sessions.

---

## Files And Responsibilities

Create:

- `app/schemas/client/agent.py`  
  Agent request/response schemas and `AgentPlan` whitelist validation.
- `app/services/common/agent_planner.py`  
  Rule-based intent recognition, URL/service extraction, missing-field detection, and safe tool planning.
- `app/services/common/llm_provider.py`  
  Rule provider, OpenAI-compatible provider, timeout/fallback behavior, and prompt evidence limiting.
- `app/services/client/agent.py`  
  Agent orchestration: session persistence, multi-turn context merge, diagnosis execution, LLM report response.
- `app/api/client/v1/agent.py`  
  Client Agent API routes.
- `migrations/versions/20260802_0004_add_agent_sessions.py`  
  Agent session/message tables and `diagnosis_tasks.agent_session_id`.
- Tests:
  - `tests/models/test_agent_model.py`
  - `tests/schemas/test_agent_schemas.py`
  - `tests/services/common/test_agent_planner.py`
  - `tests/services/common/test_llm_provider.py`
  - `tests/services/common/test_diagnostic_tools_selected.py`
  - `tests/services/client/test_agent_service.py`
  - `tests/api/client/test_agent_api.py`

Modify:

- `app/models/diagnosis.py`  
  Add `AgentSession`, `AgentMessage`, and nullable indexed `DiagnosisTask.agent_session_id`.
- `app/schemas/client/diagnosis.py`  
  Add `agent_session_id` to diagnosis response.
- `app/services/common/diagnostic_tools.py`  
  Add selected-tool execution while keeping `run_all()` compatible.
- `app/services/client/diagnosis.py`  
  Add `create_task_from_agent()` and pass-through selected tools.
- `app/core/config.py`  
  Add LLM configuration fields.
- `.env.example`  
  Document V3 LLM configuration.
- `app/route/router_registry.py`  
  Register client `/api/v1/agent` routes.
- `app/static/netpulse.html`  
  Add Agent conversation panel.
- `README.md`, `docs/README.md`, `docs/interview/01-项目讲解材料.md`, `docs/interview/02-问题与复盘材料.md`  
  Document V3 usage and interview explanation.

---

### Task 1: Agent Data Model And Migration

**Files:**
- Modify: `app/models/diagnosis.py`
- Modify: `app/schemas/client/diagnosis.py`
- Create: `migrations/versions/20260802_0004_add_agent_sessions.py`
- Test: `tests/models/test_agent_model.py`
- Test: `tests/schemas/test_diagnosis_schemas.py`

**Interfaces:**
- Produces model: `AgentSession`
- Produces model: `AgentMessage`
- Produces column: `DiagnosisTask.agent_session_id`
- Produces response field: `DiagnosisTaskResponse.agent_session_id: Optional[int] = None`

- [ ] **Step 1: Write failing model tests**

Create `tests/models/test_agent_model.py`:

```python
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
```

- [ ] **Step 2: Extend diagnosis schema test**

In `tests/schemas/test_diagnosis_schemas.py`, update the model-like object in `test_response_schema_validates_from_model_like_object`:

```python
"agent_session_id": 12,
```

Add assertion:

```python
assert response.agent_session_id == 12
```

- [ ] **Step 3: Run tests to verify failure**

Run:

```powershell
.\venv\Scripts\python.exe -m pytest tests\models\test_agent_model.py tests\schemas\test_diagnosis_schemas.py -v
```

Expected: FAIL because `AgentSession`, `AgentMessage`, or `agent_session_id` is not implemented yet.

- [ ] **Step 4: Add ORM models**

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
    agent_session_id = Column(Integer, nullable=True, index=True)
    status = Column(String(50), nullable=False, default="pending", index=True)
    overall_status = Column(String(50), nullable=False, default="unknown", index=True)
    summary = Column(String(500), nullable=True)
    agent_report = Column(Text, nullable=True)
    raw_results = Column(JSON, nullable=False, default=list)
    error_message = Column(Text, nullable=True)


class AgentSession(BaseModel):
    __tablename__ = "agent_sessions"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    title = Column(String(120), nullable=False, index=True)
    status = Column(String(50), nullable=False, default="collecting", index=True)
    intent = Column(String(80), nullable=True, index=True)
    target_url = Column(String(2048), nullable=True, index=True)
    docker_service = Column(String(255), nullable=True, index=True)
    last_diagnosis_task_id = Column(Integer, nullable=True, index=True)
    summary = Column(String(500), nullable=True)


class AgentMessage(BaseModel):
    __tablename__ = "agent_messages"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    session_id = Column(Integer, nullable=False, index=True)
    role = Column(String(30), nullable=False, index=True)
    content = Column(Text, nullable=False)
    message_metadata = Column(JSON, nullable=False, default=dict)
```

- [ ] **Step 5: Add diagnosis response field**

Modify `DiagnosisTaskResponse` in `app/schemas/client/diagnosis.py`:

```python
agent_session_id: Optional[int] = None
```

Place it near `monitor_target_id` so task source fields stay grouped.

- [ ] **Step 6: Add Alembic migration**

Create `migrations/versions/20260802_0004_add_agent_sessions.py`:

```python
"""add_agent_sessions

Revision ID: 20260802_0004
Revises: 20260802_0003
Create Date: 2026-08-02 16:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20260802_0004"
down_revision: Union[str, None] = "20260802_0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "agent_sessions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column(
            "status",
            sa.String(length=50),
            server_default="collecting",
            nullable=False,
        ),
        sa.Column("intent", sa.String(length=80), nullable=True),
        sa.Column("target_url", sa.String(length=2048), nullable=True),
        sa.Column("docker_service", sa.String(length=255), nullable=True),
        sa.Column("last_diagnosis_task_id", sa.Integer(), nullable=True),
        sa.Column("summary", sa.String(length=500), nullable=True),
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
    op.create_index(op.f("ix_agent_sessions_id"), "agent_sessions", ["id"])
    op.create_index(op.f("ix_agent_sessions_title"), "agent_sessions", ["title"])
    op.create_index(op.f("ix_agent_sessions_status"), "agent_sessions", ["status"])
    op.create_index(op.f("ix_agent_sessions_intent"), "agent_sessions", ["intent"])
    op.create_index(op.f("ix_agent_sessions_target_url"), "agent_sessions", ["target_url"])
    op.create_index(
        op.f("ix_agent_sessions_docker_service"),
        "agent_sessions",
        ["docker_service"],
    )
    op.create_index(
        op.f("ix_agent_sessions_last_diagnosis_task_id"),
        "agent_sessions",
        ["last_diagnosis_task_id"],
    )

    op.create_table(
        "agent_messages",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("session_id", sa.Integer(), nullable=False),
        sa.Column("role", sa.String(length=30), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column(
            "message_metadata",
            sa.JSON(),
            server_default=sa.text("'{}'::json"),
            nullable=False,
        ),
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
    op.create_index(op.f("ix_agent_messages_id"), "agent_messages", ["id"])
    op.create_index(op.f("ix_agent_messages_session_id"), "agent_messages", ["session_id"])
    op.create_index(op.f("ix_agent_messages_role"), "agent_messages", ["role"])

    op.add_column(
        "diagnosis_tasks",
        sa.Column("agent_session_id", sa.Integer(), nullable=True),
    )
    op.create_index(
        op.f("ix_diagnosis_tasks_agent_session_id"),
        "diagnosis_tasks",
        ["agent_session_id"],
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_diagnosis_tasks_agent_session_id"), "diagnosis_tasks")
    op.drop_column("diagnosis_tasks", "agent_session_id")

    op.drop_index(op.f("ix_agent_messages_role"), "agent_messages")
    op.drop_index(op.f("ix_agent_messages_session_id"), "agent_messages")
    op.drop_index(op.f("ix_agent_messages_id"), "agent_messages")
    op.drop_table("agent_messages")

    op.drop_index(op.f("ix_agent_sessions_last_diagnosis_task_id"), "agent_sessions")
    op.drop_index(op.f("ix_agent_sessions_docker_service"), "agent_sessions")
    op.drop_index(op.f("ix_agent_sessions_target_url"), "agent_sessions")
    op.drop_index(op.f("ix_agent_sessions_intent"), "agent_sessions")
    op.drop_index(op.f("ix_agent_sessions_status"), "agent_sessions")
    op.drop_index(op.f("ix_agent_sessions_title"), "agent_sessions")
    op.drop_index(op.f("ix_agent_sessions_id"), "agent_sessions")
    op.drop_table("agent_sessions")
```

- [ ] **Step 7: Run focused tests**

Run:

```powershell
.\venv\Scripts\python.exe -m pytest tests\models\test_agent_model.py tests\schemas\test_diagnosis_schemas.py -v
```

Expected: PASS.

- [ ] **Step 8: Compile changed Python files**

Run:

```powershell
.\venv\Scripts\python.exe -m py_compile app\models\diagnosis.py app\schemas\client\diagnosis.py migrations\versions\20260802_0004_add_agent_sessions.py tests\models\test_agent_model.py tests\schemas\test_diagnosis_schemas.py
```

Expected: exit code 0.

- [ ] **Step 9: Commit**

Run:

```bash
git add app/models/diagnosis.py app/schemas/client/diagnosis.py migrations/versions/20260802_0004_add_agent_sessions.py tests/models/test_agent_model.py tests/schemas/test_diagnosis_schemas.py
git commit -m "feat: add agent session models"
```

---

### Task 2: Agent Schemas And Rule Planner

**Files:**
- Create: `app/schemas/client/agent.py`
- Create: `app/services/common/agent_planner.py`
- Test: `tests/schemas/test_agent_schemas.py`
- Test: `tests/services/common/test_agent_planner.py`

**Interfaces:**
- Produces: `ALLOWED_AGENT_TOOLS`
- Produces: `AgentSessionCreate`
- Produces: `AgentMessageCreate`
- Produces: `AgentPlan`
- Produces: `AgentMessageResponse`
- Produces: `AgentSessionResponse`
- Produces: `AgentSessionDetail`
- Produces: `AgentPlanner.plan(message: str, previous_context: dict | None = None) -> AgentPlan`

- [ ] **Step 1: Write failing schema tests**

Create `tests/schemas/test_agent_schemas.py`:

```python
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
```

- [ ] **Step 2: Write failing planner tests**

Create `tests/services/common/test_agent_planner.py`:

```python
from app.services.common.agent_planner import AgentPlanner


def test_planner_asks_for_url_when_missing():
    plan = AgentPlanner().plan("我的接口访问很慢")

    assert plan.intent == "slow_http_api"
    assert plan.target_url is None
    assert plan.required_fields == ["target_url"]
    assert plan.tools == []
    assert "URL" in plan.reason


def test_planner_extracts_first_http_url_and_service():
    plan = AgentPlanner().plan(
        "帮我诊断 http://app:8001/api/v1/config/health 和 http://other:8001/health，服务名 app"
    )

    assert plan.intent == "general_diagnosis"
    assert plan.target_url == "http://app:8001/api/v1/config/health"
    assert plan.docker_service == "app"
    assert plan.required_fields == []
    assert plan.tools == [
        "dns_lookup",
        "ping_check",
        "tcp_check",
        "http_check",
        "docker_status",
        "docker_logs",
    ]


def test_planner_uses_slow_http_tool_order():
    plan = AgentPlanner().plan(
        "接口响应很慢，地址 http://app:8001/api/v1/config/health，服务名 app"
    )

    assert plan.intent == "slow_http_api"
    assert plan.tools == [
        "dns_lookup",
        "tcp_check",
        "http_check",
        "docker_logs",
    ]


def test_planner_merges_previous_context_for_multi_turn():
    plan = AgentPlanner().plan(
        "服务名 app",
        previous_context={"target_url": "http://app:8001/api/v1/config/health"},
    )

    assert plan.target_url == "http://app:8001/api/v1/config/health"
    assert plan.docker_service == "app"
    assert plan.required_fields == []


def test_planner_rejects_non_http_url_as_missing_target():
    plan = AgentPlanner().plan("帮我诊断 ftp://app/config，服务名 app")

    assert plan.target_url is None
    assert plan.required_fields == ["target_url"]
    assert plan.tools == []


def test_planner_drops_unsafe_service_name():
    plan = AgentPlanner().plan(
        "帮我诊断 http://app:8001/api/v1/config/health，服务名 app;rm -rf /"
    )

    assert plan.docker_service is None
    assert "docker_status" not in plan.tools
    assert "docker_logs" not in plan.tools


def test_planner_external_access_issue_mentions_boundary_evidence():
    plan = AgentPlanner().plan(
        "Windows 浏览器打不开，但是 Ubuntu 里 curl http://app:8001/api/v1/config/health 正常"
    )

    assert plan.intent == "external_access_issue"
    assert "tcp_check" in plan.tools
    assert "http_check" in plan.tools
    assert "端口" in plan.reason or "边界" in plan.reason or "HTTP" in plan.reason
```

- [ ] **Step 3: Run tests to verify failure**

Run:

```powershell
.\venv\Scripts\python.exe -m pytest tests\schemas\test_agent_schemas.py tests\services\common\test_agent_planner.py -v
```

Expected: FAIL because `app.schemas.client.agent` and `app.services.common.agent_planner` do not exist.

- [ ] **Step 4: Add Agent schemas**

Create `app/schemas/client/agent.py`:

```python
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
```

- [ ] **Step 5: Add rule planner**

Create `app/services/common/agent_planner.py`:

```python
import re
from typing import Any

from app.schemas.client.agent import AgentPlan
from app.services.common.diagnostic_tools import validate_docker_service_name


URL_PATTERN = re.compile(r"https?://[^\s，。；;、]+", flags=re.IGNORECASE)
SERVICE_PATTERNS = [
    re.compile(r"(?:Docker\s*)?服务名(?:是|为|:|：)?\s*([A-Za-z0-9_.-]+)", re.I),
    re.compile(r"服务\s+([A-Za-z0-9_.-]+)", re.I),
]


class AgentPlanner:
    def plan(
        self,
        message: str,
        previous_context: dict[str, Any] | None = None,
    ) -> AgentPlan:
        context = previous_context or {}
        target_url = self._extract_url(message) or context.get("target_url")
        docker_service = (
            self._extract_docker_service(message) or context.get("docker_service")
        )
        intent = self._detect_intent(message)

        if not target_url:
            return AgentPlan(
                intent=intent,
                target_url=None,
                docker_service=docker_service,
                required_fields=["target_url"],
                tools=[],
                reason="缺少目标 URL，无法开始网络诊断，请补充 HTTP 或 HTTPS 地址。",
            )

        tools = self._tools_for_intent(intent, bool(docker_service))
        return AgentPlan(
            intent=intent,
            target_url=target_url,
            docker_service=docker_service,
            required_fields=[],
            tools=tools,
            reason=self._build_reason(intent, bool(docker_service)),
        )

    @staticmethod
    def _extract_url(message: str) -> str | None:
        match = URL_PATTERN.search(message)
        return match.group(0) if match else None

    @staticmethod
    def _extract_docker_service(message: str) -> str | None:
        for pattern in SERVICE_PATTERNS:
            match = pattern.search(message)
            if not match:
                continue
            try:
                return validate_docker_service_name(match.group(1))
            except ValueError:
                return None
        return None

    @staticmethod
    def _detect_intent(message: str) -> str:
        lowered = message.lower()
        if ("windows" in lowered or "浏览器" in message) and (
            "ubuntu" in lowered or "curl" in lowered
        ):
            return "external_access_issue"
        if any(word in message for word in ["慢", "响应慢", "超时"]):
            return "slow_http_api"
        if any(word in message for word in ["容器", "Docker", "docker", "退出"]):
            return "docker_issue"
        if any(word in message for word in ["启动不了", "打不开", "访问失败", "挂了"]):
            return "service_down"
        if URL_PATTERN.search(message):
            return "general_diagnosis"
        return "unknown"

    @staticmethod
    def _tools_for_intent(intent: str, has_docker_service: bool) -> list[str]:
        if intent == "slow_http_api":
            tools = ["dns_lookup", "tcp_check", "http_check"]
            if has_docker_service:
                tools.append("docker_logs")
            return tools

        if intent == "docker_issue":
            tools = ["tcp_check"]
            if has_docker_service:
                tools.extend(["docker_status", "docker_logs"])
            return tools

        if intent == "external_access_issue":
            tools = ["tcp_check", "http_check"]
            if has_docker_service:
                tools.append("docker_status")
            return tools

        tools = ["dns_lookup", "ping_check", "tcp_check", "http_check"]
        if has_docker_service:
            tools.extend(["docker_status", "docker_logs"])
        return tools

    @staticmethod
    def _build_reason(intent: str, has_docker_service: bool) -> str:
        docker_text = "，并结合 Docker 信息" if has_docker_service else ""
        if intent == "slow_http_api":
            return f"用户描述接口访问慢，需要检查 DNS、端口、HTTP 响应时间{docker_text}。"
        if intent == "docker_issue":
            return "用户描述容器或服务异常，需要检查端口连通性和 Docker 状态日志。"
        if intent == "external_access_issue":
            return "用户描述 Windows 浏览器和 Ubuntu curl 表现不同，需要检查 HTTP、端口和网络边界证据。"
        if intent == "service_down":
            return f"用户描述服务不可用，需要检查解析、连通性、端口、HTTP 状态{docker_text}。"
        return f"用户提供了目标地址，执行通用网络诊断{docker_text}。"
```

- [ ] **Step 6: Run focused tests**

Run:

```powershell
.\venv\Scripts\python.exe -m pytest tests\schemas\test_agent_schemas.py tests\services\common\test_agent_planner.py -v
```

Expected: PASS.

- [ ] **Step 7: Compile changed Python files**

Run:

```powershell
.\venv\Scripts\python.exe -m py_compile app\schemas\client\agent.py app\services\common\agent_planner.py tests\schemas\test_agent_schemas.py tests\services\common\test_agent_planner.py
```

Expected: exit code 0.

- [ ] **Step 8: Commit**

Run:

```bash
git add app/schemas/client/agent.py app/services/common/agent_planner.py tests/schemas/test_agent_schemas.py tests/services/common/test_agent_planner.py
git commit -m "feat: add agent planning schemas"
```

---

### Task 3: LLM Provider And Configuration

**Files:**
- Modify: `app/core/config.py`
- Modify: `.env.example`
- Create: `app/services/common/llm_provider.py`
- Test: `tests/services/common/test_llm_provider.py`

**Interfaces:**
- Produces dataclass: `DiagnosisReportContext`
- Produces class: `RuleLLMProvider`
- Produces class: `OpenAICompatibleLLMProvider`
- Produces function: `get_llm_provider() -> RuleLLMProvider | OpenAICompatibleLLMProvider`
- Produces config fields: `LLM_PROVIDER`, `LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL`, `LLM_TIMEOUT_SECONDS`

- [ ] **Step 1: Write failing provider tests**

Create `tests/services/common/test_llm_provider.py`:

```python
import json
import urllib.error

import pytest

from app.services.common.llm_provider import (
    DiagnosisReportContext,
    OpenAICompatibleLLMProvider,
    RuleLLMProvider,
)


@pytest.mark.asyncio
async def test_rule_provider_asks_for_missing_fields():
    provider = RuleLLMProvider()

    message = await provider.generate_agent_reply(
        intent="slow_http_api",
        required_fields=["target_url"],
    )

    assert "URL" in message
    assert "补充" in message


@pytest.mark.asyncio
async def test_rule_provider_uses_fallback_report():
    provider = RuleLLMProvider()
    context = DiagnosisReportContext(
        target_url="http://app:8001/api/v1/config/health",
        overall_status="healthy",
        results=[{"tool": "http_check", "status": "success", "summary": "HTTP 200"}],
        fallback_report="总体状态：正常",
    )

    message = await provider.generate_diagnosis_report(context)

    assert "总体状态：正常" in message


@pytest.mark.asyncio
async def test_openai_provider_falls_back_when_api_key_missing():
    provider = OpenAICompatibleLLMProvider(
        api_key="",
        base_url="https://example.com/v1",
        model="demo",
    )

    message = await provider.generate_diagnosis_report(
        DiagnosisReportContext(
            target_url="http://app:8001/api/v1/config/health",
            overall_status="warning",
            results=[],
            fallback_report="规则报告",
        )
    )

    assert message == "规则报告"


@pytest.mark.asyncio
async def test_openai_provider_extracts_message_from_compatible_response(monkeypatch):
    captured = {}

    def fake_urlopen(request, timeout):
        captured["timeout"] = timeout
        captured["headers"] = dict(request.header_items())
        payload = json.dumps(
            {"choices": [{"message": {"content": "大模型报告"}}]}
        ).encode("utf-8")

        class Response:
            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

            def read(self):
                return payload

        return Response()

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    provider = OpenAICompatibleLLMProvider(
        api_key="key",
        base_url="https://example.com/v1",
        model="demo",
        timeout_seconds=3,
    )

    message = await provider.generate_diagnosis_report(
        DiagnosisReportContext(
            target_url="http://app:8001/api/v1/config/health",
            overall_status="healthy",
            results=[],
            fallback_report="规则报告",
        )
    )

    assert message == "大模型报告"
    assert captured["timeout"] == 3
    assert captured["headers"]["Authorization"] == "Bearer key"


@pytest.mark.asyncio
async def test_openai_provider_falls_back_on_request_error(monkeypatch):
    def fake_urlopen(request, timeout):
        raise urllib.error.URLError("network down")

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    provider = OpenAICompatibleLLMProvider(
        api_key="key",
        base_url="https://example.com/v1",
        model="demo",
    )

    message = await provider.generate_diagnosis_report(
        DiagnosisReportContext(
            target_url="http://app:8001/api/v1/config/health",
            overall_status="unhealthy",
            results=[],
            fallback_report="规则报告",
        )
    )

    assert message == "规则报告"
```

- [ ] **Step 2: Run tests to verify failure**

Run:

```powershell
.\venv\Scripts\python.exe -m pytest tests\services\common\test_llm_provider.py -v
```

Expected: FAIL because `llm_provider.py` does not exist.

- [ ] **Step 3: Add config fields**

Modify `app/core/config.py` inside `Settings`:

```python
    # LLM 配置
    LLM_PROVIDER: str = "rule"
    LLM_API_KEY: str = ""
    LLM_BASE_URL: str = ""
    LLM_MODEL: str = ""
    LLM_TIMEOUT_SECONDS: int = 30
```

- [ ] **Step 4: Update `.env.example`**

Add:

```env
# Optional LLM provider
LLM_PROVIDER=rule
LLM_API_KEY=
LLM_BASE_URL=
LLM_MODEL=
LLM_TIMEOUT_SECONDS=30
```

- [ ] **Step 5: Add provider implementation**

Create `app/services/common/llm_provider.py`:

```python
import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any

from starlette.concurrency import run_in_threadpool

from app.core.config import settings


@dataclass
class DiagnosisReportContext:
    target_url: str
    overall_status: str
    results: list[dict[str, Any]]
    fallback_report: str


class RuleLLMProvider:
    async def generate_agent_reply(
        self,
        intent: str,
        required_fields: list[str],
    ) -> str:
        if "target_url" in required_fields:
            return "我还需要目标 URL 才能开始诊断。请补充 HTTP 或 HTTPS 地址。"
        return "我还需要更多诊断信息，请补充目标地址或故障现象。"

    async def generate_diagnosis_report(self, context: DiagnosisReportContext) -> str:
        return context.fallback_report


class OpenAICompatibleLLMProvider:
    def __init__(
        self,
        api_key: str,
        base_url: str,
        model: str,
        timeout_seconds: int = 30,
        fallback: RuleLLMProvider | None = None,
    ):
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout_seconds = timeout_seconds
        self.fallback = fallback or RuleLLMProvider()

    async def generate_agent_reply(
        self,
        intent: str,
        required_fields: list[str],
    ) -> str:
        return await self.fallback.generate_agent_reply(intent, required_fields)

    async def generate_diagnosis_report(self, context: DiagnosisReportContext) -> str:
        if not self.api_key or not self.base_url or not self.model:
            return await self.fallback.generate_diagnosis_report(context)

        try:
            return await run_in_threadpool(self._request_report, context)
        except (OSError, ValueError, KeyError, IndexError, urllib.error.URLError):
            return await self.fallback.generate_diagnosis_report(context)

    def _request_report(self, context: DiagnosisReportContext) -> str:
        payload = {
            "model": self.model,
            "messages": [
                {
                    "role": "system",
                    "content": "你是网络故障诊断助手，只根据给定诊断证据生成中文报告。",
                },
                {
                    "role": "user",
                    "content": self._build_prompt(context),
                },
            ],
            "temperature": 0.2,
        }
        request = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=self.timeout_seconds) as response:
            data = json.loads(response.read().decode("utf-8"))
        return data["choices"][0]["message"]["content"].strip()

    @staticmethod
    def _build_prompt(context: DiagnosisReportContext) -> str:
        evidence = [
            {
                "tool": result.get("tool"),
                "status": result.get("status"),
                "summary": result.get("summary"),
            }
            for result in context.results[:8]
        ]
        return (
            f"目标: {context.target_url}\n"
            f"总体状态: {context.overall_status}\n"
            f"诊断证据: {json.dumps(evidence, ensure_ascii=False)}\n"
            f"规则报告: {context.fallback_report}\n"
            "请输出面向运维人员的简洁中文诊断报告，包含关键发现、可能原因和建议操作。"
        )


def get_llm_provider():
    if settings.LLM_PROVIDER == "openai_compatible":
        return OpenAICompatibleLLMProvider(
            api_key=settings.LLM_API_KEY,
            base_url=settings.LLM_BASE_URL,
            model=settings.LLM_MODEL,
            timeout_seconds=settings.LLM_TIMEOUT_SECONDS,
        )
    return RuleLLMProvider()
```

- [ ] **Step 6: Run provider tests**

Run:

```powershell
.\venv\Scripts\python.exe -m pytest tests\services\common\test_llm_provider.py -v
```

Expected: PASS.

- [ ] **Step 7: Compile changed Python files**

Run:

```powershell
.\venv\Scripts\python.exe -m py_compile app\core\config.py app\services\common\llm_provider.py tests\services\common\test_llm_provider.py
```

Expected: exit code 0.

- [ ] **Step 8: Commit**

Run:

```bash
git add app/core/config.py .env.example app/services/common/llm_provider.py tests/services/common/test_llm_provider.py
git commit -m "feat: add llm provider fallback"
```

---

### Task 4: Selected Diagnostic Tool Execution

**Files:**
- Modify: `app/services/common/diagnostic_tools.py`
- Modify: `app/services/client/diagnosis.py`
- Test: `tests/services/common/test_diagnostic_tools_selected.py`
- Test: `tests/services/client/test_diagnosis_service.py`

**Interfaces:**
- Produces: `DiagnosticToolRunner.run_selected(target_url: str, docker_service: str | None, tools: list[str] | None) -> tuple[ParsedTarget, list[ToolResult]]`
- Produces: `DiagnosisService.create_task_from_agent(db, target_url, docker_service, agent_session_id, tools) -> DiagnosisTaskResponse`

- [ ] **Step 1: Write failing selected-tool tests**

Create `tests/services/common/test_diagnostic_tools_selected.py`:

```python
import pytest

from app.services.common.diagnostic_tools import DiagnosticToolRunner, ToolResult


class StubRunner(DiagnosticToolRunner):
    def dns_lookup(self, host):
        return ToolResult("dns_lookup", "success", "dns")

    def ping_host(self, host):
        return ToolResult("ping_check", "success", "ping")

    def check_tcp_port(self, host, port):
        return ToolResult("tcp_check", "success", "tcp")

    def check_http_endpoint(self, target_url):
        return ToolResult("http_check", "success", "http")

    def inspect_docker_service(self, service_name):
        return ToolResult("docker_status", "success", "docker status")

    def read_docker_logs(self, service_name, tail=100):
        return ToolResult("docker_logs", "success", "docker logs")


def test_run_selected_none_keeps_default_all_behavior():
    target, results = StubRunner().run_selected(
        "http://app:8001/api/v1/config/health",
        "app",
        None,
    )

    assert target.host == "app"
    assert [result.tool for result in results] == [
        "dns_lookup",
        "ping_check",
        "tcp_check",
        "http_check",
        "docker_status",
        "docker_logs",
    ]


def test_run_selected_empty_tools_executes_no_tools():
    target, results = StubRunner().run_selected(
        "http://app:8001/api/v1/config/health",
        "app",
        [],
    )

    assert target.host == "app"
    assert results == []


def test_run_selected_rejects_unknown_tool():
    with pytest.raises(ValueError, match="不支持"):
        StubRunner().run_selected(
            "http://app:8001/api/v1/config/health",
            "app",
            ["rm_rf"],
        )


def test_run_selected_rejects_docker_tool_without_service_name():
    with pytest.raises(ValueError, match="Docker"):
        StubRunner().run_selected(
            "http://app:8001/api/v1/config/health",
            None,
            ["docker_logs"],
        )
```

- [ ] **Step 2: Run tests to verify failure**

Run:

```powershell
.\venv\Scripts\python.exe -m pytest tests\services\common\test_diagnostic_tools_selected.py -v
```

Expected: FAIL because `run_selected()` does not exist.

- [ ] **Step 3: Add selected execution**

Modify `DiagnosticToolRunner` in `app/services/common/diagnostic_tools.py`:

```python
    def run_selected(
        self,
        target_url: str,
        docker_service: str | None = None,
        tools: list[str] | None = None,
    ) -> tuple[ParsedTarget, list[ToolResult]]:
        if tools is None:
            return self.run_all(target_url, docker_service)

        target = parse_target_url(target_url)
        safe_service_name = validate_docker_service_name(docker_service)
        selected = []
        for tool in tools:
            if tool == "dns_lookup":
                selected.append(self.dns_lookup(target.host))
            elif tool == "ping_check":
                selected.append(self.ping_host(target.host))
            elif tool == "tcp_check":
                selected.append(self.check_tcp_port(target.host, target.port))
            elif tool == "http_check":
                selected.append(self.check_http_endpoint(target_url))
            elif tool == "docker_status":
                if not safe_service_name:
                    raise ValueError("执行 Docker 状态检查需要 Docker 服务名")
                selected.append(self.inspect_docker_service(safe_service_name))
            elif tool == "docker_logs":
                if not safe_service_name:
                    raise ValueError("执行 Docker 日志检查需要 Docker 服务名")
                selected.append(self.read_docker_logs(safe_service_name))
            else:
                raise ValueError(f"不支持的诊断工具: {tool}")

        return target, selected
```

- [ ] **Step 4: Add diagnosis service Agent path**

Modify `app/services/client/diagnosis.py`:

```python
    async def create_task_from_agent(
        self,
        db: AsyncSession,
        target_url: str,
        docker_service: str | None,
        agent_session_id: int,
        tools: list[str] | None,
    ) -> DiagnosisTaskResponse:
        return await self._create_task_record(
            db=db,
            target_url=target_url,
            docker_service=docker_service,
            monitor_target_id=None,
            agent_session_id=agent_session_id,
            tools=tools,
        )
```

Change `_create_task_record` signature:

```python
    async def _create_task_record(
        self,
        db: AsyncSession,
        target_url: str,
        docker_service: str | None,
        monitor_target_id: int | None,
        agent_session_id: int | None = None,
        tools: list[str] | None = None,
    ) -> DiagnosisTaskResponse:
        target, results = await run_in_threadpool(
            self.tool_runner.run_selected,
            target_url,
            docker_service,
            tools,
        )
```

When constructing `DiagnosisTask`, add:

```python
agent_session_id=agent_session_id,
```

Existing `create_task()` and `create_task_from_monitor()` must pass no `tools`, so they still execute default full diagnosis.

- [ ] **Step 5: Add service test for Agent linkage**

Append to `tests/services/client/test_diagnosis_service.py`:

```python
@pytest.mark.asyncio
async def test_create_task_from_agent_stores_agent_session_id(db_session):
    service = DiagnosisService(tool_runner=FakeToolRunner(), report_service=FakeReportService())

    response = await service.create_task_from_agent(
        db_session,
        "http://app:8001/api/v1/config/health",
        "app",
        agent_session_id=9,
        tools=["http_check"],
    )

    assert response.agent_session_id == 9
```

If the existing test file uses different fixtures/fakes, adapt only the fixture names and keep the assertion unchanged.

- [ ] **Step 6: Run focused tests**

Run:

```powershell
.\venv\Scripts\python.exe -m pytest tests\services\common\test_diagnostic_tools_selected.py tests\services\client\test_diagnosis_service.py -v
```

Expected: PASS.

- [ ] **Step 7: Compile changed Python files**

Run:

```powershell
.\venv\Scripts\python.exe -m py_compile app\services\common\diagnostic_tools.py app\services\client\diagnosis.py tests\services\common\test_diagnostic_tools_selected.py tests\services\client\test_diagnosis_service.py
```

Expected: exit code 0.

- [ ] **Step 8: Commit**

Run:

```bash
git add app/services/common/diagnostic_tools.py app/services/client/diagnosis.py tests/services/common/test_diagnostic_tools_selected.py tests/services/client/test_diagnosis_service.py
git commit -m "feat: support agent selected diagnostics"
```

---

### Task 5: Agent Orchestration Service And API

**Files:**
- Create: `app/services/client/agent.py`
- Create: `app/api/client/v1/agent.py`
- Modify: `app/route/router_registry.py`
- Test: `tests/services/client/test_agent_service.py`
- Test: `tests/api/client/test_agent_api.py`

**Interfaces:**
- Produces: `AgentOrchestratorService`
- Produces singleton: `agent_service`
- Produces route prefix: `/api/v1/agent`

- [ ] **Step 1: Write failing API route test**

Create `tests/api/client/test_agent_api.py`:

```python
from app.api.client.v1 import agent


def test_agent_router_registers_expected_paths():
    paths = {route.path for route in agent.router.routes}

    assert "/sessions" in paths
    assert "/sessions/{session_id}/messages" in paths
    assert "/sessions/{session_id}" in paths
```

- [ ] **Step 2: Write failing service test**

Create `tests/services/client/test_agent_service.py`:

```python
import pytest

from app.schemas.client.agent import AgentSessionCreate
from app.services.client.agent import AgentOrchestratorService


class FakePlanner:
    def __init__(self, plan):
        self.plan = plan

    def plan(self, message, previous_context=None):
        return self.plan


class FakeProvider:
    async def generate_agent_reply(self, intent, required_fields):
        return "请补充目标 URL"

    async def generate_diagnosis_report(self, context):
        return f"自然报告: {context.overall_status}"


class FakeDiagnosisService:
    async def create_task_from_agent(
        self,
        db,
        target_url,
        docker_service,
        agent_session_id,
        tools,
    ):
        class Response:
            id = 33
            target_url = target_url
            overall_status = "healthy"
            raw_results = []
            agent_report = "规则报告"

        return Response()


@pytest.mark.asyncio
async def test_create_session_collects_missing_url(db_session, agent_plan_missing_url):
    service = AgentOrchestratorService(
        planner=FakePlanner(agent_plan_missing_url),
        diagnosis=FakeDiagnosisService(),
        llm_provider=FakeProvider(),
    )

    response = await service.create_session(
        db_session,
        AgentSessionCreate(message="我的接口访问很慢"),
    )

    assert response.status == "collecting"
    assert response.last_diagnosis_task_id is None
    assert "URL" in response.assistant_message


@pytest.mark.asyncio
async def test_create_session_runs_diagnosis_when_plan_ready(db_session, agent_plan_ready):
    service = AgentOrchestratorService(
        planner=FakePlanner(agent_plan_ready),
        diagnosis=FakeDiagnosisService(),
        llm_provider=FakeProvider(),
    )

    response = await service.create_session(
        db_session,
        AgentSessionCreate(message="帮我诊断 http://app:8001/api/v1/config/health"),
    )

    assert response.status == "completed"
    assert response.last_diagnosis_task_id == 33
    assert response.assistant_message == "自然报告: healthy"
```

Add fixtures in the same file:

```python
@pytest.fixture
def agent_plan_missing_url():
    from app.schemas.client.agent import AgentPlan

    return AgentPlan(
        intent="slow_http_api",
        target_url=None,
        docker_service=None,
        required_fields=["target_url"],
        tools=[],
        reason="缺少目标 URL",
    )


@pytest.fixture
def agent_plan_ready():
    from app.schemas.client.agent import AgentPlan

    return AgentPlan(
        intent="general_diagnosis",
        target_url="http://app:8001/api/v1/config/health",
        docker_service="app",
        required_fields=[],
        tools=["http_check"],
        reason="信息完整",
    )
```

If the repository test DB fixture has a different name, adapt `db_session` to the existing fixture used by service tests.

- [ ] **Step 3: Run tests to verify failure**

Run:

```powershell
.\venv\Scripts\python.exe -m pytest tests\services\client\test_agent_service.py tests\api\client\test_agent_api.py -v
```

Expected: FAIL because service and API modules do not exist.

- [ ] **Step 4: Add service implementation**

Create `app/services/client/agent.py`:

```python
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.diagnosis import AgentMessage, AgentSession
from app.schemas.client.agent import (
    AgentMessageResponse,
    AgentPlan,
    AgentSessionCreate,
    AgentSessionDetail,
    AgentSessionResponse,
)
from app.services.client.diagnosis import DiagnosisService, diagnosis_service
from app.services.common.agent_planner import AgentPlanner
from app.services.common.llm_provider import (
    DiagnosisReportContext,
    RuleLLMProvider,
    get_llm_provider,
)


class AgentOrchestratorService:
    def __init__(
        self,
        planner: AgentPlanner | None = None,
        diagnosis: DiagnosisService | None = None,
        llm_provider=None,
    ):
        self.planner = planner or AgentPlanner()
        self.diagnosis = diagnosis or diagnosis_service
        self.llm_provider = llm_provider

    async def create_session(
        self,
        db: AsyncSession,
        payload: AgentSessionCreate,
    ) -> AgentSessionResponse:
        plan = self.planner.plan(payload.message)
        session = AgentSession(
            title=payload.message[:120],
            status="collecting" if plan.required_fields else "running",
            intent=plan.intent,
            target_url=plan.target_url,
            docker_service=plan.docker_service,
            summary=plan.reason,
        )
        db.add(session)
        await db.flush()
        await self._add_message(db, session.id, "user", payload.message, {})
        return await self._respond(db, session, plan)

    async def continue_session(
        self,
        db: AsyncSession,
        session_id: int,
        message: str,
    ) -> AgentSessionResponse | None:
        session = await self.get_session_model(db, session_id)
        if not session:
            return None

        await self._add_message(db, session.id, "user", message, {})
        plan = self.planner.plan(
            message,
            {
                "target_url": session.target_url,
                "docker_service": session.docker_service,
            },
        )
        session.status = "collecting" if plan.required_fields else "running"
        session.intent = plan.intent
        session.target_url = plan.target_url
        session.docker_service = plan.docker_service
        session.summary = plan.reason
        return await self._respond(db, session, plan)

    async def _respond(
        self,
        db: AsyncSession,
        session: AgentSession,
        plan: AgentPlan,
    ) -> AgentSessionResponse:
        provider = self.llm_provider or get_llm_provider()
        if plan.required_fields:
            assistant_message = await provider.generate_agent_reply(
                plan.intent,
                plan.required_fields,
            )
            await self._add_message(
                db,
                session.id,
                "assistant",
                assistant_message,
                {"plan": plan.model_dump()},
            )
            await db.flush()
            await db.refresh(session)
            return self._to_response(session, assistant_message, plan)

        try:
            diagnosis = await self.diagnosis.create_task_from_agent(
                db,
                plan.target_url,
                plan.docker_service,
                session.id,
                tools=plan.tools,
            )
            session.last_diagnosis_task_id = diagnosis.id
            session.status = "completed"
            assistant_message = await provider.generate_diagnosis_report(
                DiagnosisReportContext(
                    target_url=diagnosis.target_url,
                    overall_status=diagnosis.overall_status,
                    results=diagnosis.raw_results,
                    fallback_report=diagnosis.agent_report or "",
                )
            )
        except Exception as exc:
            session.status = "failed"
            assistant_message = f"Agent 执行诊断失败：{exc}"

        await self._add_message(
            db,
            session.id,
            "assistant",
            assistant_message,
            {"plan": plan.model_dump(), "diagnosis_task_id": session.last_diagnosis_task_id},
        )
        await db.flush()
        await db.refresh(session)
        return self._to_response(session, assistant_message, plan)

    @staticmethod
    async def _add_message(
        db: AsyncSession,
        session_id: int,
        role: str,
        content: str,
        metadata: dict,
    ) -> AgentMessage:
        message = AgentMessage(
            session_id=session_id,
            role=role,
            content=content,
            message_metadata=metadata,
        )
        db.add(message)
        await db.flush()
        return message

    @staticmethod
    async def get_session_model(
        db: AsyncSession,
        session_id: int,
    ) -> AgentSession | None:
        result = await db.execute(
            select(AgentSession).where(AgentSession.id == session_id)
        )
        return result.scalar_one_or_none()

    async def get_session_detail(
        self,
        db: AsyncSession,
        session_id: int,
    ) -> AgentSessionDetail | None:
        session = await self.get_session_model(db, session_id)
        if not session:
            return None
        result = await db.execute(
            select(AgentMessage)
            .where(AgentMessage.session_id == session_id)
            .order_by(AgentMessage.created_at.asc())
        )
        messages = [
            AgentMessageResponse.model_validate(message)
            for message in result.scalars().all()
        ]
        assistant_message = messages[-1].content if messages else ""
        response = self._to_response(session, assistant_message, None)
        return AgentSessionDetail(**response.model_dump(), messages=messages)

    @staticmethod
    async def get_sessions_query():
        return select(AgentSession).order_by(AgentSession.created_at.desc())

    @staticmethod
    def _to_response(
        session: AgentSession,
        assistant_message: str,
        plan: AgentPlan | None,
    ) -> AgentSessionResponse:
        return AgentSessionResponse(
            id=session.id,
            title=session.title,
            status=session.status,
            intent=session.intent,
            target_url=session.target_url,
            docker_service=session.docker_service,
            last_diagnosis_task_id=session.last_diagnosis_task_id,
            summary=session.summary,
            assistant_message=assistant_message,
            plan=plan,
            created_at=session.created_at,
            updated_at=session.updated_at,
        )


agent_service = AgentOrchestratorService()
```

- [ ] **Step 5: Add API router**

Create `app/api/client/v1/agent.py`:

```python
from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db, transaction
from app.exceptions.http_exceptions import APIException
from app.schemas.client.agent import AgentMessageCreate, AgentSessionCreate
from app.schemas.paginator import Paginator
from app.schemas.response import ApiResponse
from app.services.client.agent import agent_service

router = APIRouter()


@router.post("/sessions")
async def create_agent_session(
    payload: AgentSessionCreate,
    db: AsyncSession = Depends(get_db),
):
    async with transaction(db):
        result = await agent_service.create_session(db, payload)
        return ApiResponse.success(data=result)


@router.post("/sessions/{session_id}/messages")
async def continue_agent_session(
    session_id: int,
    payload: AgentMessageCreate,
    db: AsyncSession = Depends(get_db),
):
    async with transaction(db):
        result = await agent_service.continue_session(db, session_id, payload.message)
        if not result:
            raise APIException(
                status_code=status.HTTP_404_NOT_FOUND,
                message="Agent session not found",
            )
        return ApiResponse.success(data=result)


@router.get("/sessions/{session_id}")
async def get_agent_session(
    session_id: int,
    db: AsyncSession = Depends(get_db),
):
    result = await agent_service.get_session_detail(db, session_id)
    if not result:
        raise APIException(
            status_code=status.HTTP_404_NOT_FOUND,
            message="Agent session not found",
        )
    return ApiResponse.success(data=result)


@router.get("/sessions")
async def list_agent_sessions(
    page: int = 1,
    per_page: int = 10,
    db: AsyncSession = Depends(get_db),
):
    query = await agent_service.get_sessions_query()
    paginator = Paginator(query, db)
    result = await paginator.paginate(page, per_page)
    return result.response()
```

- [ ] **Step 6: Register client route**

Modify `CLIENT_ROUTES` in `app/route/router_registry.py`:

```python
    RouteConfig(
        module_path="app.api.client.v1.agent",
        prefix=f"{settings.API_V1_STR}/agent",
        tags=["client-agent"],
    ),
```

- [ ] **Step 7: Run focused tests**

Run:

```powershell
.\venv\Scripts\python.exe -m pytest tests\services\client\test_agent_service.py tests\api\client\test_agent_api.py -v
```

Expected: PASS.

- [ ] **Step 8: Compile changed Python files**

Run:

```powershell
.\venv\Scripts\python.exe -m py_compile app\services\client\agent.py app\api\client\v1\agent.py app\route\router_registry.py tests\services\client\test_agent_service.py tests\api\client\test_agent_api.py
```

Expected: exit code 0.

- [ ] **Step 9: Commit**

Run:

```bash
git add app/services/client/agent.py app/api/client/v1/agent.py app/route/router_registry.py tests/services/client/test_agent_service.py tests/api/client/test_agent_api.py
git commit -m "feat: add agent orchestration api"
```

---

### Task 6: NetPulse Frontend Agent Panel

**Files:**
- Modify: `app/static/netpulse.html`
- Modify: `tests/api/client/test_netpulse_page.py`

**Interfaces:**
- Uses API: `POST /api/v1/agent/sessions`
- Uses API: `POST /api/v1/agent/sessions/{session_id}/messages`
- Adds JS function: `sendAgentMessage`
- Adds JS function: `renderAgentReply`

- [ ] **Step 1: Write failing frontend marker test**

Append to `tests/api/client/test_netpulse_page.py`:

```python
from pathlib import Path


def test_netpulse_page_contains_agent_panel():
    html = Path("app/static/netpulse.html").read_text(encoding="utf-8")

    assert "Agent 对话诊断" in html
    assert "sendAgentMessage" in html
    assert "/api/v1/agent/sessions" in html
```

- [ ] **Step 2: Run test to verify failure**

Run:

```powershell
.\venv\Scripts\python.exe -m pytest tests\api\client\test_netpulse_page.py -v
```

Expected: FAIL because the Agent panel is not in the page yet.

- [ ] **Step 3: Add HTML panel**

Modify `app/static/netpulse.html` near existing diagnosis panels:

```html
<section class="panel agent-panel">
  <div class="panel-header">
    <div>
      <h2>Agent 对话诊断</h2>
      <p>用自然语言描述问题，Agent 会追问信息并选择安全诊断工具。</p>
    </div>
  </div>
  <div class="agent-chat" id="agentChat"></div>
  <div class="agent-input-row">
    <textarea
      id="agentMessageInput"
      rows="3"
      placeholder="例如：我的接口访问很慢，服务名 app"
    ></textarea>
    <button class="btn btn-primary" type="button" onclick="sendAgentMessage()">发送</button>
  </div>
</section>
```

- [ ] **Step 4: Add CSS**

Add near existing panel styles:

```css
.agent-chat {
  min-height: 160px;
  max-height: 280px;
  overflow: auto;
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 12px;
  background: var(--surface-soft);
}

.agent-input-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: 12px;
  margin-top: 12px;
  align-items: stretch;
}

.agent-bubble {
  max-width: 86%;
  margin-bottom: 10px;
  padding: 10px 12px;
  border-radius: 8px;
  line-height: 1.5;
  white-space: pre-wrap;
}

.agent-bubble-user {
  margin-left: auto;
  background: var(--primary);
  color: #fff;
}

.agent-bubble-assistant {
  margin-right: auto;
  background: #fff;
  border: 1px solid var(--border);
}

@media (max-width: 720px) {
  .agent-input-row {
    grid-template-columns: 1fr;
  }
}
```

- [ ] **Step 5: Add JavaScript**

Add near existing API helper functions:

```javascript
let currentAgentSessionId = null;
const agentApi = "/api/v1/agent/sessions";

function appendAgentBubble(role, content) {
  const chat = document.querySelector("#agentChat");
  const bubble = document.createElement("div");
  bubble.className = `agent-bubble agent-bubble-${role}`;
  bubble.textContent = content;
  chat.appendChild(bubble);
  chat.scrollTop = chat.scrollHeight;
}

function renderAgentReply(payload) {
  appendAgentBubble("assistant", payload.assistant_message || "Agent 已响应");
  if (payload.last_diagnosis_task_id) {
    currentTaskId = payload.last_diagnosis_task_id;
    loadTask(payload.last_diagnosis_task_id);
  }
}

async function sendAgentMessage() {
  const input = document.querySelector("#agentMessageInput");
  const message = input.value.trim();
  if (!message) {
    return;
  }

  appendAgentBubble("user", message);
  input.value = "";

  const url = currentAgentSessionId
    ? `${agentApi}/${currentAgentSessionId}/messages`
    : agentApi;
  const response = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message })
  });
  const payload = await parseApiResponse(response);
  currentAgentSessionId = payload.id;
  renderAgentReply(payload);
}
```

- [ ] **Step 6: Run frontend marker test**

Run:

```powershell
.\venv\Scripts\python.exe -m pytest tests\api\client\test_netpulse_page.py -v
```

Expected: PASS.

- [ ] **Step 7: Commit**

Run:

```bash
git add app/static/netpulse.html tests/api/client/test_netpulse_page.py
git commit -m "feat: add agent chat panel"
```

---

### Task 7: Documentation, Docker Verification, And GitHub Push

**Files:**
- Modify: `README.md`
- Modify: `docs/README.md`
- Modify: `docs/interview/01-项目讲解材料.md`
- Modify: `docs/interview/02-问题与复盘材料.md`

**Interfaces:**
- Documents API: `POST /api/v1/agent/sessions`
- Documents API: `POST /api/v1/agent/sessions/{session_id}/messages`
- Documents env: `LLM_PROVIDER`, `LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL`, `LLM_TIMEOUT_SECONDS`

- [ ] **Step 1: Update README V3 section**

Add or replace the V3 section in `README.md`:

```markdown
### V3：Agent 自主规划

计划/实现能力：
- 用户可以用自然语言描述网络或服务问题。
- Agent 会保存多轮对话上下文。
- 信息不足时，Agent 会追问目标 URL、访问位置或 Docker 服务名。
- 信息完整时，Agent 会生成白名单工具调用计划。
- Agent 复用 V1 诊断工具执行 DNS、Ping、TCP、HTTP、Docker 状态和 Docker 日志检测。
- 通过 `LLM_PROVIDER` 接入规则兜底或 OpenAI 兼容大模型。
- 没有 API Key 时，默认 `rule` Provider 仍可完整演示。

Agent API：
- `POST /api/v1/agent/sessions`
- `POST /api/v1/agent/sessions/{session_id}/messages`
- `GET /api/v1/agent/sessions/{session_id}`
- `GET /api/v1/agent/sessions`
```

- [ ] **Step 2: Update docs index**

Add to `docs/README.md`:

```markdown
9. [V3 Agent 自主规划设计](superpowers/specs/2026-08-02-netpulse-agent-v3-design.md)
   - 记录自然语言输入、Agent 会话、多轮追问、工具计划和可插拔 LLM Provider 设计。
10. [V3 实施计划](superpowers/plans/2026-08-02-netpulse-agent-v3.md)
   - 记录 V3 从模型、Planner、LLM Provider、诊断执行、服务层、API 到前端的开发拆解。
```

- [ ] **Step 3: Update interview explanation**

Add to `docs/interview/01-项目讲解材料.md`:

```markdown
### V3：Agent 自主规划

V3 把固定表单输入升级为自然语言输入。用户可以说“我的接口访问很慢”，Agent 先判断信息是否完整；如果缺少 URL，就追问用户；拿到 URL 和 Docker 服务名后，再选择 DNS、TCP、HTTP、Docker 日志等白名单工具执行诊断。真实大模型通过可插拔 LLM Provider 接入，没有 API Key 时使用规则报告兜底。

面试时可以重点讲：这个设计不是让大模型直接执行命令，而是让大模型在安全边界内增强报告表达。真正的诊断执行仍然由后端白名单工具完成。
```

- [ ] **Step 4: Update review material**

Add to `docs/interview/02-问题与复盘材料.md`:

```markdown
### 为什么 V3 选择规则 Planner + 可插拔 LLM Provider

如果让大模型直接决定并执行命令，项目会出现安全风险，也很难稳定复现。V3 选择规则 Planner，是为了把自然语言先转成可验证的结构化计划，再由系统白名单工具执行。大模型只负责生成更自然的报告，并且通过 `rule` Provider 做兜底。这样既能体现 Agent 项目的智能感，又保留工程上的稳定性和安全边界。

没有选择完整 ReAct Agent 的原因：第一版项目更适合展示“可控 Agent 闭环”，而不是追求复杂推理链。后续可以让 LLM 生成候选计划，但仍必须通过白名单校验。
```

- [ ] **Step 5: Run Alembic migration in Ubuntu Docker**

Run in Ubuntu:

```bash
cd /mnt/hgfs/agent/NetPulseAgentGitHub/.worktrees/feat-netpulse-v2
docker compose -f docker-compose.yml -f docker-compose.dev.yml exec app alembic upgrade head
```

Expected output includes:

```text
Running upgrade 20260802_0003 -> 20260802_0004, add_agent_sessions
```

- [ ] **Step 6: Run focused V3 tests in Ubuntu Docker**

Run:

```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml exec app python -m pytest \
  tests/models/test_agent_model.py \
  tests/schemas/test_agent_schemas.py \
  tests/services/common/test_agent_planner.py \
  tests/services/common/test_llm_provider.py \
  tests/services/common/test_diagnostic_tools_selected.py \
  tests/services/client/test_agent_service.py \
  tests/api/client/test_agent_api.py \
  tests/api/client/test_netpulse_page.py \
  -v
```

Expected: all selected tests PASS.

- [ ] **Step 7: Run V1/V2 regression tests in Ubuntu Docker**

Run:

```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml exec app python -m pytest \
  tests/services/common/test_diagnostic_tools.py \
  tests/services/client/test_diagnosis_service.py \
  tests/services/client/test_monitor_service.py \
  tests/api/client/test_diagnosis_api.py \
  tests/api/client/test_monitor_api.py \
  tests/schedule/test_monitor_job.py \
  -v
```

Expected: all selected tests PASS.

- [ ] **Step 8: Run manual API smoke test**

Run:

```bash
curl -X POST http://localhost:8001/api/v1/agent/sessions \
  -H "Content-Type: application/json" \
  -d '{"message":"我的接口访问很慢"}'
```

Expected response contains:

```json
{
  "code": 200,
  "data": {
    "status": "collecting",
    "intent": "slow_http_api"
  }
}
```

Then continue:

```bash
curl -X POST http://localhost:8001/api/v1/agent/sessions/1/messages \
  -H "Content-Type: application/json" \
  -d '{"message":"URL 是 http://app:8001/api/v1/config/health，服务名 app"}'
```

Expected response contains:

```json
{
  "code": 200,
  "data": {
    "status": "completed",
    "last_diagnosis_task_id": 1
  }
}
```

- [ ] **Step 9: Commit docs**

Run:

```bash
git add README.md docs/README.md docs/interview/01-项目讲解材料.md docs/interview/02-问题与复盘材料.md
git commit -m "docs: document netpulse v3 agent planning"
```

- [ ] **Step 10: Final git status and push**

Run:

```bash
git status --short --branch
git log --oneline -10
git push -u origin feat/netpulse-v2
```

Expected: branch pushed to GitHub. If GitHub warns about the existing large `docker-compose-linux-x86_64` file, note it as a pre-existing repository warning unless V3 introduced a new large file.

---

## Self-Review

Spec coverage:

- Natural language problem description: Task 2, Task 5, Task 6.
- Agent autonomous tool selection: Task 2 and Task 4.
- Multi-turn analysis and follow-up questions: Task 5 and Task 6.
- Real LLM integration: Task 3.
- Rule fallback without API key: Task 3 and Task 7.
- Tool whitelist and no arbitrary Shell execution: Task 2 and Task 4.
- V1/V2 regression protection: Task 4 and Task 7.
- Conversation/task/report traceability: Task 1 and Task 5.

Placeholder scan:

- No placeholder markers are intentionally left.
- Each task has concrete files, interfaces, test commands, expected outcomes, and commit commands.

Type consistency:

- `AgentPlan` is defined in Task 2 and consumed in Tasks 4 and 5.
- `DiagnosisReportContext` is defined in Task 3 and consumed in Task 5.
- `create_task_from_agent()` is defined in Task 4 and consumed in Task 5.
- `/api/v1/agent` is registered in Task 5 and used by Task 6 frontend code.
