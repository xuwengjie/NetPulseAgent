# NetPulse Agent 网络故障诊断平台设计文档

## 1. 项目定位

NetPulse Agent 是一个面向学习和实习展示的网络故障诊断 AI Agent 平台。项目运行在 Ubuntu VM + Docker Compose 环境中，以企业后端服务故障诊断为主，同时保留网络工程基础检测能力。

平台基于当前 FastAPI 企业级脚手架建设，复用其 Client / Backoffice 双 API 架构、PostgreSQL、Redis、Celery、Docker Compose、统一响应格式、服务层事务管理和中文文档规范。

第一版目标不是做一个庞大的运维系统，而是做出可演示、可解释、可写入简历的完整闭环：

- 用户输入一个 URL/API 地址。
- 系统执行 DNS、Ping、TCP、HTTP 等确定性检测。
- 用户可选填写 Docker 服务名，系统补充读取容器状态和最近日志。
- AI Agent 基于结构化检测结果生成中文诊断报告。
- 系统保存诊断历史，支持查询和复盘。

## 2. 目标用户与使用场景

### 2.1 目标用户

- 正在学习 AI Agent 开发的网络工程学生。
- 需要排查后端服务连通性问题的初级开发者。
- 面试或项目答辩中需要展示工程化 Agent 项目的求职者。

### 2.2 核心场景

1. API 健康检查失败
   - 用户输入 `http://VM-IP:8001/api/v1/config/health`。
   - 系统检测 DNS、端口、HTTP 状态码、响应时间和响应内容。
   - Agent 输出是否是网络、端口、防火墙、应用服务或依赖服务问题。

2. Docker 服务异常
   - 用户输入目标 URL，并选择 Docker 服务名，如 `app`、`redis`、`postgres`、`celery-worker`。
   - 系统读取容器状态、健康检查状态和最近日志。
   - Agent 总结可能原因和处理命令。

3. 后续定时巡检
   - 用户配置一组固定服务。
   - Celery Beat 定时执行诊断。
   - 异常时生成报告并保存历史。

## 3. 演进路线

### V1：规则诊断 + AI 报告

V1 使用固定诊断流程。后端先调用确定性工具，得到可信的结构化结果，再交给 AI Agent 生成自然语言报告。

V1 要解决的问题：

- URL 是否能解析。
- 主机是否可达。
- 目标端口是否开放。
- HTTP 服务是否正常响应。
- Docker 服务是否运行、是否健康。
- 最近日志中是否存在明显错误。

V1 不做的事情：

- 不让 Agent 自主决定工具调用顺序。
- 不做复杂告警通知。
- 不接入真实生产服务器权限管理。
- 不支持大规模多主机监控。

### V2：定时巡检 + 异常报告

V2 将 V1 的单次诊断能力接入 Celery Beat，支持周期性巡检。

新增能力：

- 配置巡检目标。
- 定时执行诊断任务。
- 保存每次巡检结果。
- 对异常结果生成 AI 报告。
- 在后台查看异常趋势和历史记录。

### V3：Agent 自主规划工具调用

V3 在工具体系稳定后，引入 Agent Orchestrator。用户可以用自然语言描述问题，Agent 根据问题类型自主选择工具。

示例：

- 用户说“接口访问很慢”，Agent 优先调用 DNS、TCP、HTTP 延迟检测和 Docker 日志工具。
- 用户说“服务启动不了”，Agent 优先调用 Docker 状态、容器日志、端口映射工具。
- 用户说“浏览器打不开但 VM 里 curl 正常”，Agent 会关注防火墙、端口映射和外部访问路径。

## 4. 系统架构

```text
Client API
    |
    v
Diagnosis Service
    |
    +--> DNS Tool
    +--> Ping Tool
    +--> TCP Port Tool
    +--> HTTP Tool
    +--> Docker Status Tool
    +--> Docker Logs Tool
    |
    v
Structured Diagnosis Result
    |
    v
Agent Report Service
    |
    v
PostgreSQL Diagnosis Records

Backoffice API
    |
    v
Diagnosis History / Statistics

Celery Beat (V2)
    |
    v
Scheduled Diagnosis Jobs
```

## 5. 模块设计

### 5.1 Client API 模块

建议目录：

- `app/api/client/v1/diagnosis.py`
- `app/schemas/client/diagnosis.py`
- `app/services/client/diagnosis.py`

职责：

- 创建手动诊断任务。
- 查询诊断任务详情。
- 查询当前用户或公开的诊断历史。

第一版接口草案：

```text
POST /api/v1/diagnosis/tasks
GET  /api/v1/diagnosis/tasks/{task_id}
GET  /api/v1/diagnosis/tasks
```

### 5.2 Backoffice API 模块

建议目录：

- `app/api/backoffice/v1/diagnosis.py`
- `app/schemas/backoffice/diagnosis.py`
- `app/services/backoffice/diagnosis.py`

职责：

- 查看全部诊断历史。
- 按状态、目标、时间筛选。
- 查看异常任务和失败原因统计。

第一版接口草案：

```text
GET /api/v1/backoffice/diagnosis/tasks
GET /api/v1/backoffice/diagnosis/tasks/{task_id}
GET /api/v1/backoffice/diagnosis/statistics
```

### 5.3 Diagnostic Tools 模块

建议目录：

- `app/services/common/diagnostic_tools.py`

职责：

- 封装所有确定性诊断工具。
- 每个工具返回统一结构。
- 工具内部处理超时、异常和错误信息。

工具清单：

- `dns_lookup(host)`
- `ping_host(host)`
- `check_tcp_port(host, port)`
- `check_http_endpoint(url)`
- `inspect_docker_service(service_name)`
- `read_docker_logs(service_name, tail=100)`

统一工具结果结构：

```json
{
  "tool": "http_check",
  "status": "success",
  "summary": "HTTP 200, response time 36ms",
  "data": {
    "status_code": 200,
    "response_time_ms": 36
  },
  "error": null
}
```

### 5.4 Diagnosis Service 模块

建议目录：

- `app/services/client/diagnosis.py`

职责：

- 创建诊断任务。
- 解析 URL。
- 按固定顺序调用工具。
- 汇总诊断结果。
- 调用 Agent Report Service 生成报告。
- 保存任务状态和结果。

V1 固定调用顺序：

1. URL 解析。
2. DNS 检测。
3. Ping 检测。
4. TCP 端口检测。
5. HTTP 检测。
6. Docker 状态检测，可选。
7. Docker 日志读取，可选。
8. AI 报告生成。

### 5.5 Agent Report Service 模块

建议目录：

- `app/services/common/agent_report.py`

职责：

- 接收结构化诊断结果。
- 构造中文 Prompt。
- 调用大模型生成诊断报告。
- 在大模型不可用时返回规则兜底报告。

报告内容：

- 总体状态：正常、警告、异常。
- 关键发现。
- 可能原因。
- 建议操作。
- 可复制的排查命令。
- 原始检测摘要。

### 5.6 Scheduled Diagnosis 模块

V2 预留目录：

- `app/schedule/jobs/diagnosis.py`

职责：

- 定时读取巡检目标。
- 调用 Diagnosis Service 执行诊断。
- 保存巡检历史。
- 对异常任务生成报告。

## 6. 数据模型设计

### 6.1 DiagnosisTask

建议表名：`diagnosis_tasks`

字段：

- `id`: 主键。
- `target_url`: 诊断目标 URL。
- `host`: 解析后的主机。
- `port`: 解析后的端口。
- `docker_service`: 可选 Docker 服务名。
- `status`: `pending`、`running`、`success`、`warning`、`failed`。
- `overall_status`: `healthy`、`warning`、`unhealthy`、`unknown`。
- `summary`: 简短结论。
- `agent_report`: AI 生成的完整报告。
- `raw_results`: JSON，保存工具结果。
- `error_message`: 系统异常信息。
- `created_at`: 创建时间，使用 TIMESTAMPTZ。
- `updated_at`: 更新时间，使用 TIMESTAMPTZ。

### 6.2 DiagnosisTarget

V2 建议表名：`diagnosis_targets`

字段：

- `id`: 主键。
- `name`: 巡检目标名称。
- `target_url`: 目标 URL。
- `docker_service`: 可选 Docker 服务名。
- `enabled`: 是否启用。
- `interval_seconds`: 巡检间隔。
- `last_status`: 最近状态。
- `last_checked_at`: 最近检查时间。
- `created_at`: 创建时间，使用 TIMESTAMPTZ。
- `updated_at`: 更新时间，使用 TIMESTAMPTZ。

## 7. 状态判定规则

V1 使用简单清晰的规则，便于解释：

- DNS 失败：整体状态为 `unhealthy`。
- TCP 端口不可达：整体状态为 `unhealthy`。
- HTTP 状态码为 500-599：整体状态为 `unhealthy`。
- HTTP 状态码为 400-499：整体状态为 `warning`。
- HTTP 响应时间超过 2000ms：整体状态为 `warning`。
- Docker 服务不存在或未运行：整体状态为 `unhealthy`。
- Docker 服务运行但 healthcheck 不健康：整体状态为 `warning` 或 `unhealthy`。
- 日志中出现 `ERROR`、`Exception`、`Traceback`、`Connection refused`：整体状态至少为 `warning`。

若所有关键检测通过，整体状态为 `healthy`。

## 8. 错误处理

错误分为两类：

1. 诊断目标异常
   - 例如 DNS 失败、端口关闭、HTTP 500。
   - 这类错误属于业务诊断结果，任务应正常完成，但整体状态为 `warning` 或 `unhealthy`。

2. 系统执行异常
   - 例如命令执行超时、Docker 权限不足、数据库写入失败。
   - 任务状态应标记为 `failed`，并保存 `error_message`。

API 返回统一使用 `ApiResponse`。

## 9. 安全与权限边界

V1 运行在用户自己的 Ubuntu VM 中，默认只诊断用户明确输入的目标。

安全约束：

- Docker 服务名必须做白名单或安全字符校验，只允许字母、数字、下划线、横杠和点。
- 命令执行必须使用参数数组，不拼接未经处理的 Shell 字符串。
- HTTP 检测设置超时时间，避免长时间阻塞。
- Docker 日志只读取最近 N 行，默认 100 行。
- Agent 报告不能替代原始检测数据，报告中必须保留结构化检测摘要。

## 10. 测试策略

### 单元测试

- URL 解析测试。
- 状态判定规则测试。
- 工具结果结构测试。
- Docker 服务名校验测试。

### 服务层测试

- 诊断成功流程。
- DNS 失败流程。
- HTTP 500 流程。
- Docker 服务不存在流程。
- Agent 不可用时的兜底报告流程。

### 手动验收

使用脚手架自带健康检查接口：

```bash
curl http://localhost:8001/api/v1/config/health
```

可构造的异常场景：

- 输入不存在域名，验证 DNS 失败。
- 输入未开放端口，验证 TCP 失败。
- 停止 `redis` 或 `app` 容器，验证 Docker 状态异常。
- 输入错误路径，验证 HTTP 404 warning。

## 11. 简历表达

推荐简历描述：

```text
NetPulse Agent 网络故障诊断平台
- 基于 FastAPI + PostgreSQL + Redis + Celery + Docker Compose 构建网络故障诊断 AI Agent 平台。
- 实现 DNS、Ping、TCP 端口、HTTP 健康检查、Docker 服务状态和容器日志等诊断工具。
- 设计规则诊断 + AI 报告生成流程，将结构化检测结果转化为中文故障分析和处理建议。
- 预留 Celery Beat 定时巡检和 Agent 自主工具规划能力，支持从单次诊断演进到自动化运维助手。
```

面试讲解重点：

- 为什么先做确定性工具，再做 Agent 调度。
- 如何避免 AI 直接胡说，使用结构化检测结果约束报告。
- 如何复用企业级脚手架的分层架构、事务、统一响应和 Docker 环境。
- 后续如何升级成 Agent 自主规划工具调用。

## 12. V1 默认实现决策

V1 按以下默认决策进入实现计划，后续如有明确需求再调整：

- 大模型接入：服务层预留真实大模型调用接口；如果没有配置 API Key，则自动使用本地规则报告兜底，保证项目能独立演示。
- Docker 命令：优先支持 Docker Compose V2 的 `docker compose`，并在工具层集中封装，后续可兼容旧版 `docker-compose`。
- 演示方式：V1 先使用 Swagger/API 演示，不做前端页面；等诊断闭环稳定后再考虑 Vue 前端。
- 任务执行方式：V1 先同步执行单次诊断，确保链路简单清晰；V2 再引入 Celery Beat 定时巡检。
 
