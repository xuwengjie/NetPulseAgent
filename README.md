# NetPulse Agent 网络故障诊断 AI Agent 平台

NetPulse Agent 是一个面向学习、实习面试和运维排障场景的网络故障诊断 AI Agent 项目。用户可以输入目标 URL 和可选 Docker 服务名，也可以用自然语言描述问题；系统会规划诊断工具，执行 DNS、Ping、TCP、HTTP、Docker 容器状态、Docker 日志等检测，并生成中文诊断报告。

项目基于 FastAPI 企业级脚手架开发，复用了 Client / Backoffice 双 API 架构、PostgreSQL、Redis、Celery、Docker Compose、统一响应格式和分层工程结构。

## 核心能力

- 诊断目标 URL 的 DNS 解析、Ping 连通性、TCP 端口可达性和 HTTP 状态。
- 通过 Docker Engine API 读取宿主机容器状态、健康检查状态和最近日志。
- 将每个工具结果统一封装为结构化 `ToolResult`。
- 根据结构化结果生成中文 Agent 诊断报告。
- 保存诊断历史到 PostgreSQL。
- 支持巡检目标配置、定时巡检、24 小时异常趋势统计和单目标历史追踪。
- 在控制台中区分“目标 #id”和“任务 #id”，支持从异常趋势定位巡检目标、从最近诊断打开 Agent 报告。
- 巡检目标删除采用归档方式，默认不参与当前统计和趋势，误删后可以在控制台恢复。
- 支持将诊断任务导出为 Markdown 报告，便于复盘、提交作业和面试展示。
- 支持 Agent 对话诊断：用户用自然语言描述问题，系统自动提取 URL、Docker 服务名和故障意图。
- Agent 可按意图选择白名单诊断工具，信息不足时进行多轮追问。
- LLM Provider 支持默认规则模式和 OpenAI-compatible 模式，没有 API Key 也能运行。
- 提供 Swagger API 文档和可视化诊断控制台。

## 访问入口

开发环境默认端口为 `8001`。

| 功能 | 地址 |
| --- | --- |
| NetPulse 诊断控制台 | `/client/netpulse` |
| Client Swagger | `/client/docs` |
| Backoffice Swagger | `/backoffice/docs` |
| 健康检查 | `/api/v1/config/health` |
| 创建诊断任务 | `POST /api/v1/diagnosis/tasks` |
| 诊断历史 | `GET /api/v1/diagnosis/tasks` |
| Agent 会话诊断 | `POST /api/v1/agent/sessions` |
| Agent 多轮消息 | `POST /api/v1/agent/sessions/{session_id}/messages` |
| 巡检目标 | `GET /api/v1/monitor-targets` |
| 异常趋势 | `GET /api/v1/monitor-targets/trends?hours=24` |
| 恢复归档目标 | `POST /api/v1/monitor-targets/{target_id}/restore` |
| 报告导出 | `GET /api/v1/diagnosis/tasks/{task_id}/export` |

在 Windows 浏览器中访问时，将地址中的主机替换为 Ubuntu VM IP，例如：

```text
http://192.168.x.x:8001/client/netpulse
```

## 快速启动

在 Ubuntu VM 中进入共享目录：

```bash
cd /mnt/hgfs/agent/NetPulseAgent
```

准备 `.env`，其中 `DOCKER_GID` 应与宿主机 Docker socket 的组 ID 一致：

```bash
stat -c '%g' /var/run/docker.sock
```

示例：

```env
ENV=development
PROJECT_NAME=netpulse
API_PORT=8001

POSTGRES_USER=postgres
POSTGRES_PASSWORD=postgres
POSTGRES_HOST=postgres
POSTGRES_PORT=5432
POSTGRES_DB=app

REDIS_HOST=redis
REDIS_PORT=6379
REDIS_PASSWORD=redis

DOCKER_GID=115
SECRET_KEY=netpulse-dev-secret-key-change-in-production
```

启动服务：

```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d --build
```

执行数据库迁移：

```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml exec app alembic upgrade head
```

验证：

```bash
curl http://localhost:8001/api/v1/config/health
```

## 诊断请求示例

```bash
curl -X POST http://localhost:8001/api/v1/diagnosis/tasks \
  -H "Content-Type: application/json" \
  -d '{"target_url":"http://localhost:8001/api/v1/config/health","docker_service":"app"}'
```

返回结果中重点看：

```text
data.overall_status
data.summary
data.agent_report
data.raw_results
```

## Agent 对话诊断示例

如果只描述现象，Agent 会先追问缺失信息：

```bash
curl -X POST http://localhost:8001/api/v1/agent/sessions \
  -H "Content-Type: application/json" \
  -d '{"message":"我的接口访问很慢"}'
```

如果描述中包含目标地址和服务名，Agent 会自动规划并执行诊断：

```bash
curl -X POST http://localhost:8001/api/v1/agent/sessions \
  -H "Content-Type: application/json" \
  -d '{"message":"帮我诊断 http://app:8001/api/v1/config/health，服务名 app"}'
```

返回结果中重点看：

```text
data.status
data.intent
data.plan.tools
data.assistant_message
data.last_diagnosis_task_id
```

## 项目架构

```text
app/api/client/v1/diagnosis.py
  接收诊断请求，返回统一 API 响应

app/services/client/diagnosis.py
  编排诊断流程，调用工具，保存任务

app/api/client/v1/agent.py
  接收自然语言 Agent 会话和多轮消息

app/services/client/agent.py
  编排 Agent 会话、追问、诊断执行和报告生成

app/services/common/agent_planner.py
  将自然语言转换为安全的结构化诊断计划

app/services/common/llm_provider.py
  默认规则报告和 OpenAI-compatible 大模型报告增强

app/services/common/diagnostic_tools.py
  DNS / Ping / TCP / HTTP / Docker 状态 / Docker 日志工具

app/services/common/agent_report.py
  将结构化检测结果生成中文诊断报告

app/models/diagnosis.py
  diagnosis_tasks 数据表模型

app/services/client/monitor.py
  巡检目标管理、定时扫描、异常趋势统计和单目标历史查询

app/static/netpulse.html
  NetPulse 可视化诊断控制台
```

整体流程：

```text
用户输入目标或自然语言问题
  -> API 路由
  -> Agent Orchestrator / Diagnosis Service
  -> Agent Planner 选择工具
  -> Diagnostic Tools
  -> Agent Report Service / LLM Provider
  -> PostgreSQL
  -> 前端控制台 / Swagger 展示
```

## 技术栈

- FastAPI + Starlette + Uvicorn
- PostgreSQL + SQLAlchemy Async ORM + Alembic
- Redis + Celery + Celery Beat
- Docker Compose
- Python 标准库网络能力：`socket`、`urllib`、`subprocess`
- Docker Engine API over `/var/run/docker.sock`
- 可插拔 LLM Provider：默认 `rule`，可选 `openai_compatible`
- HTML + CSS + JavaScript 单页诊断控制台

## 面试材料

项目讲解和复盘材料已经整理成两份独立文档：

- [项目讲解材料](docs/interview/01-项目讲解材料.md)
  - 面向零基础读者，以面试讲解视角说明项目背景、设计思路、实现步骤、架构分层、V1 到 V2 演进和简历表达。
- [问题与复盘材料](docs/interview/02-问题与复盘材料.md)
  - 整理开发过程中的真实问题、根因、解决方案、技术取舍，以及“为什么选这个方案、不选其他方案”的回答模板。

推荐面试讲解顺序：

1. 打开 `/client/netpulse` 展示可视化诊断。
2. 打开 `/client/docs` 展示 API。
3. 讲 `diagnostic_tools.py` 中的工具封装。
4. 讲 `diagnosis.py` 服务层如何用线程池避免阻塞。
5. 讲 V2 定时巡检、异常趋势、目标归档恢复和 Markdown 报告导出。
6. 讲 V3 自然语言 Agent 如何提取 URL、选择工具、缺信息时追问。
7. 讲 Docker socket、ping 缺失、chunked 响应、日志误报和 `localhost` 容器网络差异这些问题如何解决。

## 演进路线

### V1：单次诊断闭环

已实现：

- 手动创建诊断任务。
- 六类诊断工具。
- 中文报告生成。
- 诊断历史保存。
- Swagger 和前端控制台展示。

### V2：定时巡检

已实现：

- 巡检目标配置。
- 手动触发巡检。
- Celery Beat 每分钟扫描到期目标。
- 巡检目标最近状态、连续失败次数和统计概览。
- 最近 24 小时异常趋势、异常率、小时分布和异常 Top 目标。
- 单个巡检目标最近诊断历史查询。
- 运维闭环展示：巡检目标卡片显示“目标 #id”和“最近任务 #id”，最近诊断表显示“诊断任务ID、来源、巡检目标”，异常 Top 目标支持定位到目标卡片。
- 巡检目标归档与恢复：删除目标时保留历史诊断证据，归档目标默认隐藏且不污染当前趋势统计。
- Markdown 报告导出：手动诊断和巡检任务都可以导出为 `.md` 文件。
- `/client/netpulse` 巡检目标管理区域。

巡检目标如果由 Celery Worker 自动执行，目标地址建议使用 Docker Compose 服务名，例如：

```text
http://app:8001/api/v1/config/health
```

原因是 `localhost` 在不同容器内含义不同：在 app 容器中表示 app 自己，在 celery-worker 容器中表示 celery-worker 自己。使用 `app` 服务名可以保证手动巡检和自动巡检都访问同一个应用服务。

### V3：Agent 自主规划

已实现：

- 用户用自然语言描述问题。
- 规则 Planner 提取目标 URL、Docker 服务名和故障意图。
- Agent 在白名单内自主选择诊断工具，不执行任意 Shell 命令。
- 信息不足时进行多轮追问，用户补充后继续同一个会话。
- Agent 诊断任务与 `agent_session_id` 关联，方便追踪对话来源。
- 默认规则 LLM Provider 可离线运行，可选 OpenAI-compatible Provider 生成更自然报告。
- `/client/netpulse` 增加 Agent 对话诊断面板，诊断完成后自动同步右侧报告。

## 简历表达

```text
NetPulse Agent 网络故障诊断 AI Agent 平台
- 基于 FastAPI、PostgreSQL、Redis、Celery、Docker Compose 构建网络故障诊断平台，支持诊断任务创建、历史记录查询和中文报告展示。
- 实现 DNS、Ping、TCP 端口、HTTP 健康检查、Docker 容器状态和日志诊断工具，将结果统一封装为结构化 ToolResult。
- 通过 Docker Engine API 读取宿主机容器状态和日志，解决容器内缺少 Docker CLI 的问题，并处理 Docker socket 权限与 chunked 响应解析。
- 使用线程池执行阻塞诊断任务，避免 FastAPI 异步事件循环被同步网络检测阻塞。
- 基于 Celery Beat 实现定时巡检，复用诊断任务表统计最近 24 小时异常趋势、异常率和高风险目标。
- 实现轻量 Agent Orchestrator，支持自然语言问题解析、工具白名单规划、多轮追问和可插拔 LLM 报告增强。
- 设计 NetPulse 可视化诊断控制台，展示检测矩阵、Agent 中文报告、巡检目标、异常趋势、归档恢复、Markdown 报告导出和 ID 追踪闭环，提升项目演示效果。
```
