# NetPulse Agent V3 Agent 自主规划设计

## 1. 版本定位

NetPulse Agent V3 的目标，是把 V1 的“单次诊断”和 V2 的“定时巡检”升级为“自然语言驱动的轻量 Agent 诊断平台”。当前版本已经完成基础闭环：自然语言会话、规则规划、工具白名单执行、多轮追问和 LLM Provider fallback。

V3 不做完整工单系统，也不让大模型直接执行任意命令。它采用“规则 Planner + 可插拔 LLM Provider”的方案：系统先用可控规则把用户描述转换成结构化诊断计划，再调用已有诊断工具；如果配置了真实大模型，则用大模型生成更自然的中文报告，没有 API Key 时使用规则报告兜底。

## 2. 核心目标

V3 已实现四个基础能力：

- 用户用自然语言描述网络或服务问题。
- Agent 根据问题类型自主选择白名单内的诊断工具。
- Agent 在信息不足时进行多轮追问。
- 接入真实大模型，让最终报告更自然、更像运维分析说明。

## 3. 非目标

V3 第一版不做以下内容：

- 不做完整工单系统，例如指派人、优先级、SLA、关闭状态流转。
- 不做自动修复，例如自动重启容器、修改配置、执行部署命令。
- 不允许 Agent 执行任意 Shell 命令。
- 不把项目强绑定到某一个大模型厂商。
- 不做复杂前端工程化迁移，继续使用现有单文件控制台。
- 不做跨主机探针、服务拓扑、正式告警系统。

## 4. 推荐方案

采用方案 B：规则 Planner + 大模型报告增强，可扩展为大模型规划。

```text
用户自然语言描述问题
  -> Agent 会话
  -> 规则 Planner 提取 URL、Docker 服务名、故障意图
  -> 信息不足时追问用户
  -> 信息完整时生成白名单工具计划
  -> 复用 V1 诊断工具执行
  -> 保存 diagnosis_tasks
  -> LLM Provider 生成自然语言报告
  -> 返回 Agent 回复和关联诊断任务
```

选择该方案的原因：

- 规则 Planner 可控，适合网络诊断这种需要安全边界的场景。
- 白名单工具可以避免大模型幻觉导致任意命令执行风险。
- 复用 V1/V2 已验证的诊断工具，不重复造轮子。
- 大模型只负责报告增强，项目没有 API Key 时仍可演示。
- 后续可以演进为“LLM 生成计划，系统校验计划，白名单工具执行”。

## 5. 用户体验

用户可以输入类似问题：

```text
我的接口访问很慢
app 服务好像启动不了
Windows 浏览器打不开，但 Ubuntu 里 curl 正常
帮我诊断 http://app:8001/api/v1/config/health，服务名 app
```

如果信息不足，例如用户只说“我的接口访问很慢”，Agent 返回追问：

```text
我还需要目标 URL 才能开始诊断。请补充要检查的接口地址，例如 http://app:8001/api/v1/config/health。
```

如果信息完整，Agent 直接生成计划并执行：

```json
{
  "intent": "slow_http_api",
  "target_url": "http://app:8001/api/v1/config/health",
  "docker_service": "app",
  "tools": ["dns_lookup", "tcp_check", "http_check", "docker_logs"],
  "reason": "用户描述接口访问慢，需要检查解析、端口、HTTP 响应时间和容器日志。"
}
```

## 6. Agent 意图设计

V3 第一版支持有限但清晰的意图类型：

| 意图 | 用户表达示例 | 工具选择 |
| --- | --- | --- |
| `general_diagnosis` | 帮我诊断这个地址 | DNS、Ping、TCP、HTTP，可选 Docker 状态和日志 |
| `slow_http_api` | 接口很慢、响应慢 | DNS、TCP、HTTP，可选 Docker 日志 |
| `service_down` | 服务启动不了、访问失败 | DNS、Ping、TCP、HTTP，可选 Docker 状态和日志 |
| `docker_issue` | 容器异常、服务退出 | TCP、Docker 状态、Docker 日志 |
| `external_access_issue` | Windows 浏览器打不开但 Ubuntu curl 正常 | TCP、HTTP，可选 Docker 状态，并提示网络边界、端口映射、防火墙 |
| `unknown` | 描述太模糊 | 追问目标 URL 和故障现象 |

## 7. 工具白名单

Agent 只能选择以下工具：

- `dns_lookup`
- `ping_check`
- `tcp_check`
- `http_check`
- `docker_status`
- `docker_logs`

约束：

- 不允许拼接或执行 Shell 命令。
- Docker 服务名继续复用现有安全字符校验。
- URL 只允许 `http` 和 `https`。
- Docker 日志只读取最近 N 行，默认 100 行。
- 传给 LLM 的日志内容必须截断，只提供必要摘要。

## 8. 数据模型

新增轻量 Agent 会话表 `agent_sessions`：

```text
id
title
status                  collecting / running / completed / failed
intent
target_url
docker_service
last_diagnosis_task_id
summary
created_at
updated_at
```

新增 Agent 消息表 `agent_messages`：

```text
id
session_id
role                    user / assistant / system
content
message_metadata         保存计划、缺失字段、关联诊断任务 ID 等
created_at
updated_at
```

在 `diagnosis_tasks` 中新增可空字段：

```text
agent_session_id
```

关系含义：

- V1 手动诊断：`agent_session_id = null`
- V2 定时巡检：`agent_session_id = null`，`monitor_target_id` 非空
- V3 Agent 诊断：`agent_session_id = agent_sessions.id`

## 9. API 设计

新增 Client API：

```text
POST /api/v1/agent/sessions
```

创建 Agent 会话。请求：

```json
{
  "message": "我的接口访问很慢"
}
```

如果缺少 URL，返回 `collecting` 状态和追问内容。

```text
POST /api/v1/agent/sessions/{session_id}/messages
```

继续多轮对话。用户补充 URL 或服务名后，Agent 重新规划并执行诊断。

```text
GET /api/v1/agent/sessions/{session_id}
GET /api/v1/agent/sessions
```

用于查看会话详情和历史会话。

## 10. 服务层设计

### 10.1 `AgentPlanner`

路径：

```text
app/services/common/agent_planner.py
```

职责：

- 从自然语言中提取第一个 HTTP/HTTPS URL。
- 从自然语言中提取 Docker 服务名。
- 识别故障意图。
- 判断缺失字段。
- 生成 `AgentPlan`。
- 保证工具列表只包含白名单工具。

### 10.2 `AgentOrchestratorService`

路径：

```text
app/services/client/agent.py
```

职责：

- 创建 Agent 会话。
- 保存用户消息和 Agent 回复。
- 调用 Planner 生成计划。
- 信息不足时生成追问。
- 信息完整时调用诊断服务。
- 把诊断任务和 Agent 会话关联起来。
- 调用 LLM Provider 生成最终报告。
- 在服务层控制事务，符合现有脚手架规范。

### 10.3 `LLMProvider`

路径：

```text
app/services/common/llm_provider.py
```

Provider 类型：

- `rule`：默认规则 Provider，无需 API Key。
- `openai_compatible`：兼容 OpenAI Chat Completions 风格接口。

环境变量：

```env
LLM_PROVIDER=rule
LLM_API_KEY=
LLM_BASE_URL=
LLM_MODEL=
LLM_TIMEOUT_SECONDS=30
```

失败策略：

- 没有 API Key 时自动使用 `rule`。
- LLM 请求超时、失败、返回格式异常时回退到 `rule`。
- 不把 API Key、数据库密码、完整 `.env`、长日志传给 LLM。

## 11. 诊断执行策略

V3 不新增一套诊断工具系统，而是复用 V1 的 `DiagnosticToolRunner` 和 `DiagnosisService`。

需要增强：

- `DiagnosticToolRunner` 支持按工具子集执行。
- `tools=None` 表示沿用 V1/V2 默认全量诊断。
- `tools=[]` 表示不执行任何工具，不能和 `None` 混淆。
- 请求 Docker 工具但没有 Docker 服务名时，应明确拒绝或返回可解释错误。
- Agent 触发的诊断任务写入 `agent_session_id`。

## 12. 前端设计

继续使用现有单文件页面：

```text
app/static/netpulse.html
```

新增“Agent 对话诊断”区域：

- 输入自然语言问题。
- 显示用户消息和 Agent 回复。
- 显示缺失信息追问。
- 显示本次工具计划摘要。
- 诊断完成后联动显示诊断任务 ID 和报告。
- 保留 V1 手动诊断和 V2 巡检现有入口。

## 13. 错误处理

- 会话不存在：返回 404。
- 用户消息为空：返回 400。
- URL 非 HTTP/HTTPS：进入追问或返回校验错误。
- Docker 服务名不安全：不进入工具执行。
- 信息不足：状态为 `collecting`。
- 工具执行异常：诊断任务保存失败原因，Agent 会话状态为 `failed` 或返回规则报告。
- LLM 调用失败：回退 `rule` Provider。

## 14. 测试策略

单元测试：

- Agent Schema 消息清理、空消息拒绝、工具白名单拒绝。
- Agent Planner URL 提取、Docker 服务名提取、意图识别、上下文合并。
- LLM Provider 无 Key 回退、OpenAI 兼容请求构造、失败回退。
- 工具子集执行，覆盖 `tools=None` 和 `tools=[]` 的差异。

服务层测试：

- 创建会话后保存用户消息。
- 信息不足时生成追问，不执行诊断。
- 用户补充 URL 后执行诊断并关联 `agent_session_id`。
- LLM 失败时仍返回规则报告。

API 测试：

- 创建会话。
- 继续会话。
- 查询会话详情。
- 查询会话列表。

前端测试：

- `/client/netpulse` 包含 Agent 面板、API 地址和核心 JS 函数。

回归测试：

- V1 手动诊断行为不变。
- V2 定时巡检行为不变。
- 报告导出行为不变。

## 15. 面试讲解重点

V3 可以重点讲：

- 为什么 Agent 不能直接执行任意命令，而要走白名单工具。
- 为什么第一版不让 LLM 完全自由规划，而是采用规则 Planner。
- 为什么 LLM Provider 要可插拔，避免绑定某个厂商。
- 为什么没有 API Key 时仍要可运行，这体现工程兜底能力。
- 如何把自然语言输入转换成结构化工具计划。
- 如何通过 `agent_session_id` 把对话、诊断任务和报告串成闭环。

## 16. 后续演进

V3.1：让 LLM 参与生成候选计划，但必须通过白名单和参数校验。  
V3.2：增加报告对比，说明本次异常和上次正常结果的差异。  
V3.3：增加“用户确认后生成修复建议命令”，但仍不自动执行。  
V4：多主机探针、服务拓扑、根因评分和正式告警系统。
