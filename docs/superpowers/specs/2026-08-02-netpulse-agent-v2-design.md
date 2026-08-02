# NetPulse Agent V2 定时巡检设计文档

## 1. 版本定位

NetPulse Agent V2 的目标是把 V1 的“单次网络诊断工具”演进为“可持续巡检平台”。V1 已经完成一次性诊断闭环：用户输入目标 URL，系统执行 DNS、Ping、TCP、HTTP、Docker 状态和 Docker 日志检测，并保存中文诊断报告。V2 在这个基础上新增巡检目标配置、手动巡检、定时巡检、目标状态回写和异常统计。

V2 仍然保持可解释、可演示、可面试讲清楚的原则。它不追求一次性做成完整监控系统，而是让项目具备企业后端常见能力：配置管理、后台任务、状态聚合、历史追踪和异常趋势统计。

## 2. 核心目标

V2 要解决的问题：

- 用户可以配置多个长期关注的巡检目标。
- 每个巡检目标可以启用、停用，并配置巡检间隔。
- 用户可以对任意巡检目标手动触发一次诊断。
- Celery Beat 可以周期性扫描到期目标，并交给 Celery Worker 执行诊断。
- 每次巡检复用 V1 的 `DiagnosisService` 和 `diagnosis_tasks` 记录。
- 系统回写巡检目标最近状态、最近巡检时间、最近诊断任务 ID 和连续失败次数。
- 前端和 API 可以查看巡检目标列表、最近状态和统计概览。

## 3. 非目标

以下内容不放入 V2，避免范围失控：

- 不做邮件、短信、企业微信等真实告警。
- 不做 PDF、Word、Markdown 报告导出。
- 不接入真实大模型进行自主工具规划。
- 不做多用户权限隔离。
- 不做跨主机 Agent 探针。
- 不做复杂折线图和长周期监控大盘。

这些能力保留给 V2.5 或 V3。V2 只完成“目标配置 -> 定时触发 -> 诊断记录 -> 状态统计”的闭环。

## 4. 推荐架构

V2 采用“巡检目标表 + 复用诊断任务表”的架构。

```text
monitor_targets
    |
    | 手动触发 / 定时触发
    v
DiagnosisService
    |
    v
diagnosis_tasks
    |
    v
回写 monitor_targets.last_status / failure_count / last_checked_at
```

这个架构的关键点是：巡检目标只负责描述“要长期检查什么”，诊断任务仍然负责保存“某一次检查发生了什么”。这样 V1 的工具、报告、历史记录、Swagger 展示和前端结果展示都能复用。

## 5. 数据模型设计

### 5.1 `monitor_targets`

新增巡检目标表：

```text
id                    主键
name                  巡检目标名称
target_url            需要巡检的 HTTP/HTTPS 地址
docker_service        可选 Docker Compose 服务名
enabled               是否启用
interval_seconds      巡检间隔，单位秒
last_checked_at       最近一次巡检时间
last_diagnosis_task_id 最近一次诊断任务 ID
last_status           最近一次整体状态：healthy/warning/unhealthy/unknown
failure_count         连续失败次数
created_at            创建时间
updated_at            更新时间
```

字段约束：

- `name` 必填，长度不超过 100。
- `target_url` 必填，长度不超过 2048，只允许 HTTP/HTTPS。
- `docker_service` 可为空；非空时沿用 V1 Docker 服务名校验规则。
- `enabled` 默认 `true`。
- `interval_seconds` 默认 `300`，最小值 `60`，最大值 `86400`。
- `last_status` 默认 `unknown`。
- `failure_count` 默认 `0`。

### 5.2 `diagnosis_tasks`

在 V1 诊断任务表中新增可选字段：

```text
monitor_target_id
```

含义：

- 手动单次诊断创建的任务：`monitor_target_id = null`。
- 某个巡检目标产生的任务：`monitor_target_id = monitor_targets.id`。

这个字段用于查询某个巡检目标的历史诊断任务，也用于统计趋势。

## 6. API 设计

V2 提供 Client API，方便 Swagger 和前端演示。本轮不新增后台专属巡检管理接口，Backoffice 继续保留 V1 的诊断历史和统计能力。

### 6.1 巡检目标管理

```text
POST   /api/v1/monitor-targets
GET    /api/v1/monitor-targets
GET    /api/v1/monitor-targets/{target_id}
PUT    /api/v1/monitor-targets/{target_id}
DELETE /api/v1/monitor-targets/{target_id}
```

创建请求：

```json
{
  "name": "本地健康检查",
  "target_url": "http://localhost:8001/api/v1/config/health",
  "docker_service": "app",
  "enabled": true,
  "interval_seconds": 300
}
```

响应重点字段：

```json
{
  "id": 1,
  "name": "本地健康检查",
  "target_url": "http://localhost:8001/api/v1/config/health",
  "docker_service": "app",
  "enabled": true,
  "interval_seconds": 300,
  "last_checked_at": null,
  "last_diagnosis_task_id": null,
  "last_status": "unknown",
  "failure_count": 0
}
```

### 6.2 巡检动作

```text
POST /api/v1/monitor-targets/{target_id}/run
POST /api/v1/monitor-targets/{target_id}/enable
POST /api/v1/monitor-targets/{target_id}/disable
```

`run` 会立即执行一次诊断，创建一条 `diagnosis_tasks` 记录，并回写该目标的最近巡检状态。

### 6.3 统计概览

```text
GET /api/v1/monitor-targets/statistics
```

返回示例：

```json
{
  "total": 3,
  "enabled": 2,
  "disabled": 1,
  "by_status": {
    "healthy": 1,
    "warning": 0,
    "unhealthy": 1,
    "unknown": 1
  },
  "recent_unhealthy_targets": [
    {
      "id": 2,
      "name": "应用健康检查",
      "target_url": "http://localhost:8001/api/v1/config/health",
      "last_status": "unhealthy",
      "failure_count": 2
    }
  ]
}
```

## 7. 服务层设计

新增 `MonitorTargetService`，负责巡检目标的业务逻辑：

- 创建巡检目标。
- 查询巡检目标列表。
- 查询巡检目标详情。
- 更新巡检目标配置。
- 启用、停用巡检目标。
- 删除巡检目标。
- 手动触发目标巡检。
- 查询统计概览。
- 扫描到期目标并批量触发巡检。

V2 需要对 V1 `DiagnosisService` 做一个小改造：新增内部方法支持从巡检目标创建诊断任务，并写入 `monitor_target_id`。原有 `POST /api/v1/diagnosis/tasks` 行为保持不变，保证 V1 不回退。

## 8. 定时任务设计

Celery Beat 每分钟触发一次扫描任务：

```text
app.schedule.jobs.monitor.execute_due_monitor_targets
```

扫描逻辑：

```text
1. 查询 enabled=true 的巡检目标。
2. 判断是否到期：
   - last_checked_at 为空，表示从未巡检，需要执行。
   - 当前时间 - last_checked_at >= interval_seconds，需要执行。
3. 对每个到期目标执行诊断。
4. 每个目标单独捕获异常，避免一个失败影响其他目标。
5. 写入 diagnosis_tasks。
6. 回写 monitor_targets 最近状态。
```

V2 第一阶段不做动态 Celery Beat 配置。采用“每分钟扫描数据库”的方式，是因为实现简单、稳定、便于解释，也避免频繁修改 Celery Beat schedule 带来的状态同步复杂度。

## 9. 状态更新规则

一次巡检完成后，根据诊断任务的 `overall_status` 回写巡检目标：

```text
healthy:
  last_status = healthy
  failure_count = 0

warning:
  last_status = warning
  failure_count 保持不变或加 1

unhealthy:
  last_status = unhealthy
  failure_count = failure_count + 1

unknown:
  last_status = unknown
  failure_count = failure_count + 1
```

V2 推荐把 `warning` 也计入连续异常次数，因为对巡检系统来说，warning 代表需要关注。为了展示更直观，前端可以把 healthy 显示为正常，warning 显示为警告，unhealthy 和 unknown 显示为异常。

## 10. 前端增强设计

继续使用 V1 的单文件控制台：

```text
app/static/netpulse.html
```

新增“巡检目标”区域：

- 顶部统计：总目标、启用中、正常、异常。
- 创建目标表单：名称、目标 URL、Docker 服务名、巡检间隔、是否启用。
- 目标列表：名称、URL、状态、连续失败次数、最近巡检时间。
- 操作按钮：手动巡检、启用、停用、删除。
- 点击最近诊断任务可以继续查看 V1 的中文报告。

前端仍然保持无构建工具、无额外依赖，方便在 FastAPI 静态路由中直接展示。

## 11. 异常处理

V2 的异常处理原则：

- 目标 URL 或 Docker 服务名不合法时，API 返回 400。
- 巡检目标不存在时，API 返回 404。
- 手动巡检失败时，尽量保存失败诊断任务，并在目标上回写 `unknown`。
- 定时巡检中单个目标失败时，记录日志并继续处理下一个目标。
- Celery 任务不得因为一个目标异常而整体中断。

## 12. 测试策略

V2 采用 TDD 实施，每个新增行为先写测试再写实现。

需要覆盖：

- `MonitorTarget` 模型字段和默认值。
- 巡检目标 schema 校验。
- `MonitorTargetService` 创建、更新、启停、统计。
- 手动触发巡检时，会创建带 `monitor_target_id` 的诊断任务。
- 到期判断逻辑：
  - 从未巡检的目标应执行。
  - 未到间隔的目标不执行。
  - 已到间隔的目标应执行。
- Celery 任务能调用扫描服务，并对单目标异常做隔离。
- Client API 能创建、查询、启停、手动运行巡检目标。
- 前端页面能访问，并包含巡检目标区域。

## 13. 面试讲解重点

V2 可以重点讲这些：

- 为什么要把“单次诊断”抽象成“巡检目标 + 诊断记录”。
- 为什么复用 V1 `diagnosis_tasks`，而不是另建一套巡检结果表。
- 为什么 Celery Beat 不为每个目标动态注册任务，而是每分钟扫描数据库。
- 为什么用 `last_status` 和 `failure_count` 回写目标表，提升列表查询效率。
- 如何保证定时任务中一个目标失败不会影响其他目标。
- 如何让 V2 不破坏 V1 的手动诊断接口。

## 14. 验收标准

V2 完成后应满足：

- 可以通过 Swagger 创建巡检目标。
- 可以查询巡检目标列表和详情。
- 可以启用、停用、删除巡检目标。
- 可以手动运行某个巡检目标，并生成诊断任务。
- `diagnosis_tasks.monitor_target_id` 能正确关联来源目标。
- Celery Beat 每分钟扫描到期目标，并自动生成诊断任务。
- 巡检目标能正确更新最近状态、最近巡检时间和连续失败次数。
- `/client/netpulse` 能展示巡检目标管理区域。
- 相关单元测试和 API 测试通过。

## 15. 后续演进

V2 完成后，可以继续演进：

- V2.5：异常报告导出、邮件告警、Webhook 通知。
- V3：自然语言输入、Agent 自主选择工具、多轮追问、大模型报告生成。
- V4：多主机探针、服务拓扑、根因定位评分。
