# NetPulse Agent V2 Trend Statistics Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 增强 V2 异常趋势统计，让巡检结果从“当前状态快照”升级为“最近 24 小时趋势、异常率、异常 Top 目标和单目标历史”。

**Architecture:** 统计数据直接复用 `diagnosis_tasks.monitor_target_id`、`overall_status`、`created_at` 和 `monitor_targets` 当前状态，不新增表，不引入时序数据库。后端服务层负责统计口径，API 只做参数入口，前端用轻量卡片、小时条和历史列表展示。

**Tech Stack:** FastAPI, SQLAlchemy Async ORM, PostgreSQL, Pydantic, HTML/CSS/JavaScript, pytest.

## Global Constraints

- 不新增前端构建工具，不引入图表库。
- 不新增数据库迁移，趋势统计基于已有诊断任务表。
- 默认统计窗口为 24 小时，接口允许传 `hours`，范围 1 到 168。
- `healthy` 视为正常；`warning`、`unhealthy`、`unknown` 视为异常。
- 自动巡检目标推荐使用 `http://app:8001/api/v1/config/health`，避免 Celery Worker 内的 `localhost` 指向自身。

---

## File Structure

- Modify `app/schemas/client/monitor.py`: 增加趋势统计和单目标历史响应模型。
- Modify `app/services/client/monitor.py`: 增加趋势统计纯函数和服务方法。
- Modify `app/api/client/v1/monitor.py`: 暴露趋势统计和目标历史 API。
- Modify `app/static/netpulse.html`: 增加趋势统计区域，并在刷新巡检目标时同步刷新趋势。
- Modify `tests/services/client/test_monitor_service.py`: 覆盖趋势统计口径。
- Modify `tests/api/client/test_monitor_api.py`: 覆盖新路由注册。
- Modify `tests/api/client/test_netpulse_page.py`: 覆盖前端趋势区域和 API 标记。
- Modify `README.md` and `docs/interview/*.md`: 同步 V2.1 能力说明和面试讲法。

---

### Task 1: Trend Statistics Service

**Files:**
- Modify: `app/services/client/monitor.py`
- Test: `tests/services/client/test_monitor_service.py`

**Interfaces:**
- Produces: `is_abnormal_status(status: str | None) -> bool`
- Produces: `build_monitor_trend_summary(targets, tasks, now: datetime, hours: int, top_limit: int = 5) -> dict`
- Produces: `MonitorTargetService.get_trends(db, hours: int = 24) -> dict`

**Steps:**

- [ ] Add failing tests for abnormal status classification and 24h trend summary.
- [ ] Run `python -m pytest tests/services/client/test_monitor_service.py -v`; expect missing import or assertion failure.
- [ ] Implement status classification, hourly buckets, abnormal rate, and Top abnormal targets.
- [ ] Run `python -m pytest tests/services/client/test_monitor_service.py -v`; expect pass.
- [ ] Commit with `git commit -m "feat: add monitor trend statistics service"`.

---

### Task 2: Trend API

**Files:**
- Modify: `app/schemas/client/monitor.py`
- Modify: `app/api/client/v1/monitor.py`
- Test: `tests/api/client/test_monitor_api.py`

**Interfaces:**
- Produces: `GET /api/v1/monitor-targets/trends?hours=24`

**Steps:**

- [ ] Add failing route registration test for `/api/v1/monitor-targets/trends`.
- [ ] Add response schemas for trend cards, hourly buckets, and top abnormal targets.
- [ ] Implement API endpoint with `hours: int = Query(24, ge=1, le=168)`.
- [ ] Run `python -m pytest tests/api/client/test_monitor_api.py -v`; expect pass.
- [ ] Commit with `git commit -m "feat: expose monitor trend api"`.

---

### Task 3: Target History API

**Files:**
- Modify: `app/schemas/client/monitor.py`
- Modify: `app/services/client/monitor.py`
- Modify: `app/api/client/v1/monitor.py`
- Test: `tests/api/client/test_monitor_api.py`

**Interfaces:**
- Produces: `MonitorTargetService.get_target_history(db, target_id: int, limit: int = 20) -> dict | None`
- Produces: `GET /api/v1/monitor-targets/{target_id}/history?limit=20`

**Steps:**

- [ ] Add failing route registration test for `/api/v1/monitor-targets/{target_id}/history`.
- [ ] Add history response schemas.
- [ ] Implement service method and API endpoint.
- [ ] Run `python -m pytest tests/api/client/test_monitor_api.py tests/services/client/test_monitor_service.py -v`; expect pass.
- [ ] Commit with `git commit -m "feat: add monitor target history api"`.

---

### Task 4: Frontend Trend Panel

**Files:**
- Modify: `app/static/netpulse.html`
- Modify: `tests/api/client/test_netpulse_page.py`

**Interfaces:**
- Uses: `/api/v1/monitor-targets/trends?hours=24`
- Adds frontend markers: `trendStats`, `loadMonitorTrends`, `renderMonitorTrends`

**Steps:**

- [ ] Add failing HTML marker test for trend panel and trend API.
- [ ] Add cards for 24h 巡检次数、异常次数、异常率、最异常目标。
- [ ] Add simple hourly trend rows without chart library.
- [ ] Ensure `loadMonitorTargets()` also refreshes trend data.
- [ ] Run `python -m pytest tests/api/client/test_netpulse_page.py -v`; expect pass.
- [ ] Commit with `git commit -m "feat: show monitor trends in netpulse console"`.

---

### Task 5: Documentation And Verification

**Files:**
- Modify: `README.md`
- Modify: `docs/README.md`
- Modify: `docs/interview/01-项目讲解材料.md`
- Modify: `docs/interview/02-问题与复盘材料.md`

**Steps:**

- [ ] Update V2 description from “基础统计” to “24h 趋势统计”。
- [ ] Explain why this version uses PostgreSQL aggregation instead of Prometheus/时序库。
- [ ] Run targeted tests in Ubuntu Docker:

```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml exec app python -m pytest \
  tests/services/client/test_monitor_service.py \
  tests/api/client/test_monitor_api.py \
  tests/api/client/test_netpulse_page.py \
  -v
```

- [ ] Manually verify:

```bash
curl "http://localhost:8001/api/v1/monitor-targets/trends?hours=24"
curl "http://localhost:8001/api/v1/monitor-targets/1/history?limit=10"
```

- [ ] Commit with `git commit -m "docs: document monitor trend statistics"`。

---

## Self-Review

- Spec coverage: 巡检趋势、异常率、异常 Top、单目标历史、前端展示均有任务覆盖。
- Placeholder scan: 无 `TBD`、`TODO` 或“稍后实现”占位。
- Type consistency: 服务方法、API 路径、前端函数名在各任务中保持一致。
