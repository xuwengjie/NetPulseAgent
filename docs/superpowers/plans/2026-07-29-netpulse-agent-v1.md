# NetPulse Agent V1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build NetPulse Agent V1: a Swagger/API-driven network fault diagnosis flow with deterministic DNS/Ping/TCP/HTTP/Docker checks, persisted diagnosis tasks, and a Chinese rule-based Agent report fallback.

**Architecture:** V1 keeps the Agent deterministic and explainable. Diagnostic tools return structured dictionaries, `DiagnosisService` persists task state and orchestrates checks, `AgentReportService` turns structured results into a Chinese report, and Client/Backoffice routers expose the workflow through the existing dual API architecture.

**Tech Stack:** FastAPI, SQLAlchemy async ORM, PostgreSQL, Alembic, Pydantic 2, Python standard library networking modules, Docker Engine API over `/var/run/docker.sock`, Docker Compose command-line fallback, pytest, single-file HTML/CSS/JS frontend console.

## Global Constraints

- Use underscores for function and variable names.
- Use hyphens for routes and enum labels.
- Use modern, non-deprecated syntax when writing code.
- Use TIMESTAMPTZ type consistently for time fields in database design.
- Use Chinese for all code comments and documentation.
- Always use `ApiResponse` from `app.schemas.response`.
- Handle transactions in the service layer.
- V1 now supports both Swagger/API demonstration and the `/client/netpulse` visual diagnosis console.
- V1 runs synchronously for single diagnosis tasks; Celery Beat is reserved for V2.
- V1 must work without a real LLM API key by using local rule-based report generation.
- Avoid new dependencies for HTTP checks; use Python standard library.

---

## File Structure

- Create `tests/services/common/test_diagnostic_tools.py`: unit tests for URL parsing, Docker service name validation, status aggregation, and report fallback inputs.
- Create `tests/services/common/test_agent_report.py`: unit tests for Chinese report generation.
- Create `tests/services/client/test_diagnosis_service.py`: service orchestration tests using fake tool runner and SQLite-style independent assertions where possible.
- Create `app/services/common/diagnostic_tools.py`: pure diagnostic helpers and safe command execution wrappers.
- Create `app/services/common/agent_report.py`: local report generator and future LLM integration boundary.
- Create `app/models/diagnosis.py`: `DiagnosisTask` ORM model.
- Create `app/schemas/client/diagnosis.py`: request/response schemas for Client API.
- Create `app/schemas/backoffice/diagnosis.py`: filter/response schemas for Backoffice API.
- Create `app/services/client/diagnosis.py`: task creation, diagnosis orchestration, task retrieval.
- Create `app/services/backoffice/diagnosis.py`: admin querying and statistics.
- Create `app/api/client/v1/diagnosis.py`: Client API routes.
- Create `app/api/backoffice/v1/diagnosis.py`: Backoffice API routes.
- Modify `app/route/router_registry.py`: register diagnosis routes.
- Modify `app/configs/client_swagger_config.py`: add `client-diagnosis` tag.
- Modify `app/configs/backoffice_swagger_config.py`: add `backoffice-diagnosis` tag.
- Create `migrations/versions/20260729_0001_add_diagnosis_tasks.py`: create `diagnosis_tasks`.
- Modify `app/models/__init__.py` only if Alembic model discovery requires it after inspection.

---

### Task 1: Diagnostic Tools

**Files:**
- Create: `app/services/common/diagnostic_tools.py`
- Test: `tests/services/common/test_diagnostic_tools.py`

**Interfaces:**
- Produces: `parse_target_url(target_url: str) -> ParsedTarget`
- Produces: `validate_docker_service_name(service_name: str | None) -> str | None`
- Produces: `determine_overall_status(results: list[ToolResult]) -> str`
- Produces: `DiagnosticToolRunner` with methods `dns_lookup`, `ping_host`, `check_tcp_port`, `check_http_endpoint`, `inspect_docker_service`, `read_docker_logs`

- [ ] **Step 1: Write failing tests**

Test cases:

```python
def test_parse_target_url_defaults_http_port():
    target = parse_target_url("http://localhost/api/v1/config/health")
    assert target.host == "localhost"
    assert target.port == 80
    assert target.path == "/api/v1/config/health"


def test_parse_target_url_defaults_https_port():
    target = parse_target_url("https://example.com/health")
    assert target.host == "example.com"
    assert target.port == 443


def test_validate_docker_service_name_rejects_shell_characters():
    with pytest.raises(ValueError):
        validate_docker_service_name("app; rm -rf /")


def test_determine_overall_status_marks_tcp_failure_unhealthy():
    results = [
        ToolResult(tool="dns_lookup", status="success", summary="DNS 正常"),
        ToolResult(tool="tcp_check", status="failed", summary="端口不可达"),
    ]
    assert determine_overall_status(results) == "unhealthy"
```

- [ ] **Step 2: Run red tests**

Run: `python -m pytest tests/services/common/test_diagnostic_tools.py -v`
Expected: FAIL because `diagnostic_tools` does not exist.

- [ ] **Step 3: Implement diagnostic tools**

Implement:

```python
@dataclass
class ParsedTarget:
    scheme: str
    host: str
    port: int
    path: str


@dataclass
class ToolResult:
    tool: str
    status: str
    summary: str
    data: dict[str, Any] = field(default_factory=dict)
    error: str | None = None
```

Use `urllib.parse`, `socket`, `subprocess.run` with list arguments, and `urllib.request`.

- [ ] **Step 4: Run green tests**

Run: `python -m pytest tests/services/common/test_diagnostic_tools.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add app/services/common/diagnostic_tools.py tests/services/common/test_diagnostic_tools.py
git commit -m "feat: add diagnostic tools"
```

---

### Task 2: Agent Report Service

**Files:**
- Create: `app/services/common/agent_report.py`
- Test: `tests/services/common/test_agent_report.py`

**Interfaces:**
- Consumes: `ToolResult`
- Produces: `AgentReportService.generate_report(target_url: str, overall_status: str, results: list[ToolResult]) -> str`

- [ ] **Step 1: Write failing tests**

Test cases:

```python
def test_generate_report_contains_status_findings_and_commands():
    service = AgentReportService()
    report = service.generate_report(
        target_url="http://localhost:8001/api/v1/config/health",
        overall_status="unhealthy",
        results=[
            ToolResult(
                tool="tcp_check",
                status="failed",
                summary="端口 8001 不可达",
                error="connection refused",
            )
        ],
    )
    assert "总体状态：异常" in report
    assert "端口 8001 不可达" in report
    assert "docker compose ps" in report
```

- [ ] **Step 2: Run red tests**

Run: `python -m pytest tests/services/common/test_agent_report.py -v`
Expected: FAIL because `agent_report` does not exist.

- [ ] **Step 3: Implement local report fallback**

Generate a deterministic Chinese Markdown-style string with sections:

- `总体状态`
- `关键发现`
- `可能原因`
- `建议操作`
- `原始检测摘要`

- [ ] **Step 4: Run green tests**

Run: `python -m pytest tests/services/common/test_agent_report.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add app/services/common/agent_report.py tests/services/common/test_agent_report.py
git commit -m "feat: add diagnosis report service"
```

---

### Task 3: Diagnosis Model And Migration

**Files:**
- Create: `app/models/diagnosis.py`
- Create: `migrations/versions/20260729_0001_add_diagnosis_tasks.py`
- Test: `tests/models/test_diagnosis_model.py`

**Interfaces:**
- Produces: `DiagnosisTask`
- Produces table: `diagnosis_tasks`

- [ ] **Step 1: Write failing model test**

Test cases:

```python
def test_diagnosis_task_table_name_and_columns():
    columns = DiagnosisTask.__table__.columns
    assert DiagnosisTask.__tablename__ == "diagnosis_tasks"
    assert "target_url" in columns
    assert "raw_results" in columns
    assert "agent_report" in columns
```

- [ ] **Step 2: Run red tests**

Run: `python -m pytest tests/models/test_diagnosis_model.py -v`
Expected: FAIL because `DiagnosisTask` does not exist.

- [ ] **Step 3: Implement model and migration**

Model columns:

- `id`
- `target_url`
- `host`
- `port`
- `docker_service`
- `status`
- `overall_status`
- `summary`
- `agent_report`
- `raw_results`
- `error_message`
- inherited `created_at`, `updated_at`

- [ ] **Step 4: Run green tests**

Run: `python -m pytest tests/models/test_diagnosis_model.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add app/models/diagnosis.py migrations/versions/20260729_0001_add_diagnosis_tasks.py tests/models/test_diagnosis_model.py
git commit -m "feat: add diagnosis task model"
```

---

### Task 4: Diagnosis Schemas

**Files:**
- Create: `app/schemas/client/diagnosis.py`
- Create: `app/schemas/backoffice/diagnosis.py`
- Test: `tests/schemas/test_diagnosis_schemas.py`

**Interfaces:**
- Produces: `DiagnosisTaskCreate`
- Produces: `DiagnosisTaskResponse`
- Produces: `BackofficeDiagnosisTaskFilter`

- [ ] **Step 1: Write failing schema tests**

Test cases:

```python
def test_create_schema_accepts_target_url_without_docker_service():
    data = DiagnosisTaskCreate(target_url="http://localhost:8001/health")
    assert str(data.target_url) == "http://localhost:8001/health"
    assert data.docker_service is None


def test_create_schema_rejects_invalid_url():
    with pytest.raises(ValidationError):
        DiagnosisTaskCreate(target_url="not-a-url")
```

- [ ] **Step 2: Run red tests**

Run: `python -m pytest tests/schemas/test_diagnosis_schemas.py -v`
Expected: FAIL because schemas do not exist.

- [ ] **Step 3: Implement schemas**

Use `BaseSchema`, `BaseResponseSchema`, `AnyHttpUrl`, and optional string filters.

- [ ] **Step 4: Run green tests**

Run: `python -m pytest tests/schemas/test_diagnosis_schemas.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add app/schemas/client/diagnosis.py app/schemas/backoffice/diagnosis.py tests/schemas/test_diagnosis_schemas.py
git commit -m "feat: add diagnosis schemas"
```

---

### Task 5: Client Diagnosis Service

**Files:**
- Create: `app/services/client/diagnosis.py`
- Test: `tests/services/client/test_diagnosis_service.py`

**Interfaces:**
- Consumes: `DiagnosticToolRunner`
- Consumes: `AgentReportService`
- Consumes: `DiagnosisTaskCreate`
- Produces: `DiagnosisService.create_task(db, data) -> DiagnosisTaskResponse`
- Produces: `DiagnosisService.get_task(db, task_id) -> DiagnosisTaskResponse | None`
- Produces: `DiagnosisService.get_tasks_query(status=None, overall_status=None, target_url=None)`

- [ ] **Step 1: Write failing service tests**

Test fake runner behavior:

```python
class FakeRunner:
    def run_all(self, target_url, docker_service=None):
        return parsed_target, results


async def test_create_task_persists_successful_diagnosis(db_session):
    service = DiagnosisService(tool_runner=FakeRunner(), report_service=AgentReportService())
    response = await service.create_task(
        db_session,
        DiagnosisTaskCreate(
            target_url="http://localhost:8001/api/v1/config/health",
            docker_service=None,
        ),
    )
    assert response.overall_status == "healthy"
    assert response.agent_report
```

- [ ] **Step 2: Run red tests**

Run: `python -m pytest tests/services/client/test_diagnosis_service.py -v`
Expected: FAIL because service does not exist.

- [ ] **Step 3: Implement service**

Implement service with dependency injection:

- default `DiagnosticToolRunner`
- default `AgentReportService`
- transaction expected from route layer or caller
- store raw tool results as JSON-serializable dictionaries

- [ ] **Step 4: Run green tests**

Run: `python -m pytest tests/services/client/test_diagnosis_service.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add app/services/client/diagnosis.py tests/services/client/test_diagnosis_service.py
git commit -m "feat: add client diagnosis service"
```

---

### Task 6: Client Diagnosis API

**Files:**
- Create: `app/api/client/v1/diagnosis.py`
- Modify: `app/route/router_registry.py`
- Modify: `app/configs/client_swagger_config.py`
- Test: `tests/api/client/test_diagnosis_api.py`

**Interfaces:**
- Consumes: `diagnosis_service`
- Produces API: `POST /api/v1/diagnosis/tasks`
- Produces API: `GET /api/v1/diagnosis/tasks/{task_id}`
- Produces API: `GET /api/v1/diagnosis/tasks`

- [ ] **Step 1: Write failing API tests**

Test cases:

```python
def test_client_diagnosis_route_is_registered():
    app = create_app()
    paths = {route.path for route in app.routes}
    assert "/api/v1/diagnosis/tasks" in paths
```

- [ ] **Step 2: Run red tests**

Run: `python -m pytest tests/api/client/test_diagnosis_api.py -v`
Expected: FAIL because route is not registered.

- [ ] **Step 3: Implement API and route registration**

Routes:

- `POST /tasks`
- `GET /tasks/{task_id}`
- `GET /tasks`

Use `ApiResponse.success` and `Paginator`.

- [ ] **Step 4: Run green tests**

Run: `python -m pytest tests/api/client/test_diagnosis_api.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add app/api/client/v1/diagnosis.py app/route/router_registry.py app/configs/client_swagger_config.py tests/api/client/test_diagnosis_api.py
git commit -m "feat: add client diagnosis api"
```

---

### Task 7: Backoffice Diagnosis API

**Files:**
- Create: `app/services/backoffice/diagnosis.py`
- Create: `app/api/backoffice/v1/diagnosis.py`
- Modify: `app/route/router_registry.py`
- Modify: `app/configs/backoffice_swagger_config.py`
- Test: `tests/api/backoffice/test_diagnosis_api.py`

**Interfaces:**
- Produces API: `GET /api/v1/backoffice/diagnosis/tasks`
- Produces API: `GET /api/v1/backoffice/diagnosis/tasks/{task_id}`
- Produces API: `GET /api/v1/backoffice/diagnosis/statistics`

- [ ] **Step 1: Write failing route tests**

Test cases:

```python
def test_backoffice_diagnosis_routes_are_registered():
    app = create_app()
    paths = {route.path for route in app.routes}
    assert "/api/v1/backoffice/diagnosis/tasks" in paths
    assert "/api/v1/backoffice/diagnosis/statistics" in paths
```

- [ ] **Step 2: Run red tests**

Run: `python -m pytest tests/api/backoffice/test_diagnosis_api.py -v`
Expected: FAIL because routes are not registered.

- [ ] **Step 3: Implement Backoffice service and API**

Use existing `get_current_admin` dependency. Restrict to authenticated admins. Use `Paginator` for list endpoint.

- [ ] **Step 4: Run green tests**

Run: `python -m pytest tests/api/backoffice/test_diagnosis_api.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add app/services/backoffice/diagnosis.py app/api/backoffice/v1/diagnosis.py app/route/router_registry.py app/configs/backoffice_swagger_config.py tests/api/backoffice/test_diagnosis_api.py
git commit -m "feat: add backoffice diagnosis api"
```

---

### Task 8: Verification And Documentation

**Files:**
- Modify: `docs/superpowers/specs/2026-07-29-netpulse-agent-design.md` only if implementation differs from design.
- Modify: `README.md` only if adding a short NetPulse usage note is useful.

**Interfaces:**
- Consumes all previous tasks.
- Produces verified V1.

- [ ] **Step 1: Run formatting**

Run: `python -m black app tests`
Expected: exit 0.

- [ ] **Step 2: Run import sorting**

Run: `python -m isort app tests`
Expected: exit 0.

- [ ] **Step 3: Run critical lint**

Run: `python -m flake8 --select=E9,F63,F7,F82 app tests`
Expected: exit 0.

- [ ] **Step 4: Run tests**

Run: `python -m pytest tests -v`
Expected: all tests pass.

- [ ] **Step 5: Verify migration imports**

Run: `python -m alembic history`
Expected: migration list includes `20260729_0001_add_diagnosis_tasks`.

- [ ] **Step 6: Commit verification/docs**

```bash
git add docs README.md
git commit -m "docs: document netpulse v1 usage"
```

