# NetPulse Agent 文档中心

这里保存 NetPulse Agent 网络故障诊断 AI Agent 平台的设计、实现、部署和面试讲解材料。

## 推荐阅读顺序

1. [项目讲解材料](interview/01-项目讲解材料.md)
   - 面向零基础读者和面试官，教学式讲清楚项目背景、设计思路、实现步骤、项目架构、V1 到 V3 演进和面试高频问答。

2. [问题与复盘材料](interview/02-问题与复盘材料.md)
   - 整理开发过程中的问题、根因、解决方案和技术取舍，重点说明为什么选择当前方案、为什么不选择其他方案。

3. [NetPulse Agent 设计文档](superpowers/specs/2026-07-29-netpulse-agent-design.md)
   - 记录 V1/V2/V3 的整体演进路线和模块设计。

4. [NetPulse Agent V1 实现计划](superpowers/plans/2026-07-29-netpulse-agent-v1.md)
   - 记录 V1 从工具层、模型层、服务层到 API 层的实施拆解。

5. [V2 定时巡检设计](superpowers/specs/2026-08-02-netpulse-agent-v2-design.md)
   - 记录巡检目标、定时扫描、状态回写和统计概览的设计。

6. [V2 实施计划](superpowers/plans/2026-08-02-netpulse-agent-v2.md)
   - 记录 V2 从模型、服务、API、Celery 到前端的开发拆解。

7. [V2.1 异常趋势统计实施计划](superpowers/plans/2026-08-02-netpulse-agent-v2-trends.md)
   - 记录最近 24 小时异常率、小时趋势、异常 Top 目标和目标历史的增强设计。

8. [Docker 部署文档](architecture/docker-deployment.md)
   - 记录 Docker Compose、Redis、Celery、容器运行和排障相关说明。

9. [V3 GitHub 下载与部署实现过程](deployment/NetPulse-Agent-V3-GitHub部署实现过程.md)
   - 记录从 GitHub 拉取 V3 分支、创建 `.env`、启动 Docker Compose、执行迁移、配置 DeepSeek 和验证 Agent 诊断的完整步骤。

10. [V3 Agent 自主规划设计](superpowers/specs/2026-08-02-netpulse-agent-v3-design.md)
   - 记录自然语言输入、规则 Planner、工具白名单、多轮追问和 LLM Provider 设计。

11. [V3 实施计划](superpowers/plans/2026-08-02-netpulse-agent-v3.md)
   - 记录 V3 从数据模型、Planner、LLM Provider、Agent API 到前端面板的开发拆解。

## 当前项目状态

V1 已完成核心闭环：

- DNS / Ping / TCP / HTTP 网络检测。
- Docker 容器状态读取。
- Docker 日志读取和关键词检测。
- 中文 Agent 诊断报告。
- PostgreSQL 诊断历史保存。
- Swagger API 文档。
- `/client/netpulse` 可视化诊断控制台。

V2 已完成定时巡检闭环：

- 巡检目标配置。
- 手动触发巡检。
- Celery Beat 每分钟扫描到期目标。
- 最近状态、连续失败次数和异常统计。
- 最近 24 小时异常率、小时分布、异常 Top 目标和单目标历史。
- 控制台区分巡检目标 ID 与诊断任务 ID，支持从异常趋势定位目标、从最近诊断打开报告。
- 删除巡检目标时采用归档方式，支持显示已归档目标和恢复误删目标。
- 手动诊断和巡检任务支持 Markdown 报告导出。
- `/client/netpulse` 巡检目标管理区域。

V3 已完成 Agent 自主规划基础闭环：

- 用户可以在 `/client/netpulse` 的 Agent 对话诊断面板输入自然语言问题。
- Agent Planner 会提取 HTTP/HTTPS URL、Docker 服务名和故障意图。
- Agent 只允许选择白名单内的诊断工具，不执行任意 Shell 命令。
- 信息不足时，Agent 会追问目标 URL 等必要字段；用户补充后继续同一会话。
- 信息完整时，Agent 会调用已有诊断服务创建 `diagnosis_tasks`，并通过 `agent_session_id` 建立会话关联。
- LLM Provider 默认使用规则模式，无需 API Key；配置 OpenAI-compatible 接口后可生成更自然的报告。

这两份面试材料建议作为 GitHub 项目介绍的重点入口：先用讲解材料建立项目全貌，再用复盘材料回答面试官关于排障、取舍和工程能力的追问。

## 常用入口

| 功能 | 地址 |
| --- | --- |
| 可视化诊断控制台 | `/client/netpulse` |
| Client Swagger | `/client/docs` |
| Backoffice Swagger | `/backoffice/docs` |
| 健康检查 | `/api/v1/config/health` |
| 创建诊断任务 | `POST /api/v1/diagnosis/tasks` |
| 查询诊断历史 | `GET /api/v1/diagnosis/tasks` |
| 创建 Agent 会话 | `POST /api/v1/agent/sessions` |
| 继续 Agent 对话 | `POST /api/v1/agent/sessions/{session_id}/messages` |
| 巡检目标 | `GET /api/v1/monitor-targets` |
| 异常趋势 | `GET /api/v1/monitor-targets/trends?hours=24` |
| 报告导出 | `GET /api/v1/diagnosis/tasks/{task_id}/export` |

## 面试讲解重点

- 为什么先做确定性工具检测，再生成 Agent 报告。
- 如何避免大模型直接“猜故障”。
- FastAPI 异步接口中为什么要把阻塞诊断放入线程池。
- 为什么通过 Docker Engine API 读取宿主机容器状态，而不是在容器里安装 Docker CLI。
- 如何处理 Docker socket 权限、chunked 响应和日志关键词误报。
- 为什么 V2.1 复用 PostgreSQL 诊断历史做趋势统计，而不是过早引入 Prometheus 或时序数据库。
- 为什么要区分“目标 #id”和“任务 #id”，避免运维人员在排障时混淆长期巡检配置和单次诊断记录。
- 为什么巡检目标使用软删除归档，而不是同步删除历史诊断任务。
- 为什么 V2 先做 Markdown 导出，而不是一开始做 PDF / Word。
- V3 为什么采用“规则 Planner + 可插拔 LLM Provider”，而不是让大模型直接执行命令。
- 如何从 V1 单次诊断演进到 V2 定时巡检、V3 Agent 自主规划。
