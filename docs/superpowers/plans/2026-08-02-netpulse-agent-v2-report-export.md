# NetPulse Agent V2 Report Export Completion Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 补齐 V2 原始计划中的“报告导出”能力，让手动诊断和自动巡检生成的 Agent 报告可以通过 API 和前端导出为 Markdown 文件。

**Architecture:** 复用现有 `diagnosis_tasks.agent_report`，不新增复杂文件存储。后端根据诊断任务 ID 拼出 Markdown 文本并通过 `Response` 返回下载内容；前端在诊断报告区和巡检目标卡片提供“导出”入口。

**Tech Stack:** FastAPI, SQLAlchemy Async ORM, PostgreSQL, Pydantic, HTML/CSS/JavaScript, pytest.

## Global Constraints

- 不做 PDF / Word 导出，V2 只补 Markdown 导出。
- 不新增对象存储，不把导出文件保存到服务器磁盘。
- 不改变 V1/V2 已有诊断和巡检数据模型。
- 手动诊断任务和自动巡检任务都必须能导出。
- 导出内容必须包含目标 URL、总体状态、摘要、Agent 中文报告、原始检测摘要和创建时间。
- 文件名使用安全格式：`netpulse-diagnosis-{task_id}.md`。

---

## 当前核验结论

原始 V2 计划项：

| 计划项 | 当前状态 | 证据 |
| --- | --- | --- |
| 巡检目标配置 | 已实现 | `app/api/client/v1/monitor.py` 提供创建、查询、更新、删除、启停接口 |
| Celery Beat 定时执行诊断 | 已实现 | `app/core/celery_app.py` 注册 `netpulse-monitor-scan-every-minute` |
| 异常趋势统计 | 已实现基础版 | `MonitorTargetService.get_statistics()` 返回目标数量、状态分布和最近异常目标 |
| 报告导出 | 未实现 | 当前只有报告查看，没有 Markdown/PDF/download 导出接口 |

说明：当前 V2 设计文档曾把“报告导出”列为非目标，并放到 V2.5。但如果按最初 README 的 V2 清单验收，需要补齐 Markdown 导出能力。

---

### Task 1: Report Export Service

**Files:**
- Create: `app/services/common/report_export.py`
- Test: `tests/services/common/test_report_export.py`

**Interfaces:**
- Produces: `build_diagnosis_markdown(diagnosis_task) -> str`
- Produces: `build_export_filename(task_id: int) -> str`

**Steps:**

- [ ] 写失败测试：给一个 model-like 诊断任务对象，断言 Markdown 包含标题、目标 URL、总体状态、摘要、Agent 报告、原始检测摘要。
- [ ] 实现 `build_export_filename(12)` 返回 `netpulse-diagnosis-12.md`。
- [ ] 实现 `build_diagnosis_markdown(diagnosis_task)`，输出结构：

```markdown
# NetPulse Agent 诊断报告

## 基本信息

- 任务 ID：
- 目标 URL：
- Docker 服务：
- 总体状态：
- 摘要：
- 创建时间：

## Agent 中文报告

...

## 原始检测摘要

- dns_lookup：success - DNS 解析正常
```

- [ ] 运行：

```bash
python -m pytest tests/services/common/test_report_export.py -v
```

- [ ] 提交：

```bash
git add app/services/common/report_export.py tests/services/common/test_report_export.py
git commit -m "feat: add diagnosis report markdown export service"
```

---

### Task 2: Report Export API

**Files:**
- Modify: `app/api/client/v1/diagnosis.py`
- Test: `tests/api/client/test_diagnosis_export_api.py`

**Interfaces:**
- Produces: `GET /api/v1/diagnosis/tasks/{task_id}/export`

**Behavior:**

- 如果任务存在，返回 Markdown 文件下载。
- `Content-Type` 使用 `text/markdown; charset=utf-8`。
- `Content-Disposition` 使用 `attachment; filename=netpulse-diagnosis-{task_id}.md`。
- 如果任务不存在，返回 404。

**Steps:**

- [ ] 写路由注册测试，断言 `/api/v1/diagnosis/tasks/{task_id}/export` 存在。
- [ ] 给 `DiagnosisService` 增加 `get_task_model(db, task_id)`，用于导出接口获取原始 ORM 对象。
- [ ] 在 `diagnosis.py` 中新增导出接口，调用 `build_diagnosis_markdown()`。
- [ ] 运行：

```bash
python -m pytest tests/api/client/test_diagnosis_export_api.py tests/api/client/test_diagnosis_api.py -v
```

- [ ] 提交：

```bash
git add app/api/client/v1/diagnosis.py app/services/client/diagnosis.py tests/api/client/test_diagnosis_export_api.py
git commit -m "feat: expose diagnosis report export api"
```

---

### Task 3: Frontend Export Entry

**Files:**
- Modify: `app/static/netpulse.html`
- Modify: `tests/api/client/test_netpulse_page.py`

**Interfaces:**
- Adds frontend marker: `exportDiagnosisReport`
- Uses API: `/api/v1/diagnosis/tasks/{task_id}/export`

**Behavior:**

- Agent 报告面板增加“导出”按钮。
- 当前没有任务时按钮禁用。
- 手动诊断、巡检目标“报告”按钮打开的报告，都可以继续导出。
- 巡检目标卡片可以保留“报告”按钮，不直接增加第二个导出按钮，避免操作太密。

**Steps:**

- [ ] 前端保存 `currentTaskId`。
- [ ] `renderTask(task)` 时更新 `currentTaskId`。
- [ ] 新增 `exportDiagnosisReport()`，通过 `window.location.href` 打开导出地址。
- [ ] 更新前端 marker 测试，断言 `exportDiagnosisReport` 和 `/export` 存在。
- [ ] 运行：

```bash
python -m pytest tests/api/client/test_netpulse_page.py -v
```

- [ ] 提交：

```bash
git add app/static/netpulse.html tests/api/client/test_netpulse_page.py
git commit -m "feat: add report export to netpulse console"
```

---

### Task 4: Documentation And Verification

**Files:**
- Modify: `README.md`
- Modify: `docs/README.md`
- Modify: `docs/interview/01-项目讲解材料.md`
- Modify: `docs/interview/02-问题与复盘材料.md`

**Steps:**

- [ ] README 的 V2 已实现列表增加“Markdown 报告导出”。
- [ ] 面试材料说明为什么先做 Markdown，不做 PDF。
- [ ] Ubuntu Docker 中执行迁移和测试：

```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml exec app python -m pytest \
  tests/services/common/test_report_export.py \
  tests/api/client/test_diagnosis_export_api.py \
  tests/api/client/test_netpulse_page.py \
  -v
```

- [ ] 手动验证导出接口：

```bash
curl -i http://localhost:8001/api/v1/diagnosis/tasks/1/export
```

期望：

```text
HTTP/1.1 200 OK
content-type: text/markdown; charset=utf-8
content-disposition: attachment; filename=netpulse-diagnosis-1.md
```

- [ ] 提交：

```bash
git add README.md docs/README.md docs/interview/01-项目讲解材料.md docs/interview/02-问题与复盘材料.md
git commit -m "docs: document diagnosis report export"
```
