# NetPulse Agent V3 GitHub 下载与部署实现过程

> 适用场景：新电脑部署、Ubuntu VM 复现项目、面试官从 GitHub 拉取 V3 版本运行。
> 推荐环境：Ubuntu 24.04/26.04 VM + Docker Compose。Windows 负责浏览器访问，Ubuntu 负责运行项目。

## 1. 部署目标

从 GitHub 下载 NetPulse Agent V3 版本，并在 Ubuntu 中通过 Docker Compose 启动完整服务：

- FastAPI 应用服务。
- PostgreSQL 数据库。
- Redis 消息队列。
- Celery Worker 后台任务。
- Celery Beat 定时巡检。
- NetPulse 可视化诊断控制台。
- V3 Agent 自然语言诊断能力。
- 可选 DeepSeek API 报告增强。

最终访问入口：

```text
http://Ubuntu-IP:8001/client/netpulse
http://Ubuntu-IP:8001/client/docs
```

## 2. 前置条件

Ubuntu 中需要具备：

- Git
- Docker
- Docker Compose Plugin
- curl
- open-vm-tools，可选，用于 VMware 共享目录

检查命令：

```bash
git --version
docker --version
docker compose version
curl --version
```

如果 Docker 没装好，先按 Docker 官方方式安装。安装完成后建议把当前用户加入 docker 组：

```bash
sudo usermod -aG docker $USER
```

然后注销重新登录，或重启 Ubuntu。

## 3. 确认 V3 分支已经推送到 GitHub

如果你是在自己本机开发完 V3 后准备让别人从 GitHub 下载，先在当前 V3 工作区执行：

```bash
git status --short --branch
git push -u origin feat/v3
```

如果已经推送过，后面新环境直接 clone 即可。

你的仓库地址：

```text
https://github.com/xuwengjie/NetPulseAgent.git
```

## 4. 从 GitHub 下载 V3 版本

在 Ubuntu 中选择一个目录，例如：

```bash
cd ~
mkdir -p projects
cd projects
```

克隆 V3 分支：

```bash
git clone -b feat/v3 https://github.com/xuwengjie/NetPulseAgent.git NetPulseAgentV3
cd NetPulseAgentV3
```

如果远端暂时没有 `feat/v3` 分支，可以先克隆默认分支，再查看远端分支：

```bash
git clone https://github.com/xuwengjie/NetPulseAgent.git NetPulseAgentV3
cd NetPulseAgentV3
git branch -a
git checkout feat/v3
```

确认当前分支：

```bash
git status --short --branch
```

正常应看到类似：

```text
## feat/v3...origin/feat/v3
```

## 5. 创建 `.env`

项目不会提交真实 `.env`，所以下载后要自己创建。

复制示例文件：

```bash
cp .env.example .env
```

查看 Docker socket 的组 ID：

```bash
stat -c '%g' /var/run/docker.sock
```

假设输出是 `115`，就编辑 `.env`：

```bash
nano .env
```

推荐开发环境配置：

```env
ENV=development
PROJECT_NAME=netpulse
API_V1_STR=/api/v1
API_PORT=8001

POSTGRES_USER=postgres
POSTGRES_PASSWORD=postgres
POSTGRES_HOST=postgres
POSTGRES_PORT=5432
POSTGRES_DB=app
POSTGRES_EXTERNAL_PORT=5433

REDIS_HOST=redis
REDIS_PORT=6379
REDIS_PASSWORD=redis
REDIS_EXTERNAL_PORT=6381

DOCKER_GID=115

SECRET_KEY=netpulse-dev-secret-key-change-in-production
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=30
REFRESH_TOKEN_EXPIRE_DAYS=7

USE_HTTP_PROXY=false
HTTP_PROXY=
HTTPS_PROXY=

LLM_PROVIDER=rule
LLM_API_KEY=
LLM_BASE_URL=
LLM_MODEL=
LLM_TIMEOUT_SECONDS=30
```

注意：

- `DOCKER_GID` 必须改成你机器实际输出值。
- `.env` 不要提交到 GitHub。
- 如果只想本地演示，不接 DeepSeek，`LLM_PROVIDER=rule` 即可。

## 6. 可选：配置 DeepSeek API

如果要让 V3 Agent 报告更自然，可以配置 DeepSeek。

编辑 `.env`：

```env
LLM_PROVIDER=openai_compatible
LLM_BASE_URL=https://api.deepseek.com
LLM_MODEL=deepseek-chat
LLM_API_KEY=你的 DeepSeek API Key
LLM_TIMEOUT_SECONDS=30
```

安全提醒：

- 不要把真实 API Key 写进 `.env.example`。
- 不要把 `.env` 提交到 GitHub。
- 如果 API Key 错误、网络失败或模型超时，系统会自动回退到 `rule` Provider。

## 7. 启动 Docker Compose

开发环境使用两个 compose 文件：

```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d --build
```

查看容器状态：

```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml ps
```

正常应看到：

- `netpulse-app`
- `netpulse-postgres`
- `netpulse-redis`
- `netpulse-celery-worker`
- `netpulse-celery-beat`

如果看到容器名冲突，例如：

```text
container name "/netpulse-redis" is already in use
```

说明旧项目还在运行，可以先在旧项目目录执行：

```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml down
```

或者本项目换一个 `PROJECT_NAME`，例如：

```env
PROJECT_NAME=netpulsev3
```

## 8. 执行数据库迁移

容器启动后执行 Alembic 迁移：

```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml exec app alembic upgrade head
```

V3 版本会创建或更新：

- `diagnosis_tasks`
- `monitor_targets`
- `agent_sessions`
- `agent_messages`

如果漏掉这一步，可能出现字段不存在、表不存在等错误。

## 9. 验证服务是否正常

### 9.1 健康检查

```bash
curl http://localhost:8001/api/v1/config/health
```

正常返回类似：

```json
{
  "code": 200,
  "message": "Success"
}
```

### 9.2 手动诊断

```bash
curl -X POST http://localhost:8001/api/v1/diagnosis/tasks \
  -H "Content-Type: application/json" \
  -d '{"target_url":"http://app:8001/api/v1/config/health","docker_service":"app"}'
```

重点看返回：

```text
data.overall_status
data.agent_report
data.raw_results
```

### 9.3 V3 Agent 对话诊断

先测试信息不足时的追问：

```bash
curl -X POST http://localhost:8001/api/v1/agent/sessions \
  -H "Content-Type: application/json" \
  -d '{"message":"我的接口访问很慢"}'
```

预期：

```text
status = collecting
intent = slow_http_api
assistant_message 提醒补充目标 URL
```

再测试信息完整时自动诊断：

```bash
curl -X POST http://localhost:8001/api/v1/agent/sessions \
  -H "Content-Type: application/json" \
  -d '{"message":"帮我诊断 http://app:8001/api/v1/config/health，服务名 app"}'
```

预期：

```text
status = completed
last_diagnosis_task_id 有值
plan.tools 不是空数组
assistant_message 是诊断报告
```

## 10. Windows 浏览器访问

在 Ubuntu 中查看 IP：

```bash
ip addr
```

找到类似 `192.168.x.x` 的地址，然后在 Windows 浏览器访问：

```text
http://192.168.x.x:8001/client/netpulse
http://192.168.x.x:8001/client/docs
```

如果浏览器打不开：

- 确认 Ubuntu 和 Windows 网络互通。
- 确认 Docker 容器正在运行。
- 确认 `API_PORT=8001`。
- 确认 VMware 网络模式不是完全隔离。

## 11. 创建 V2/V3 巡检目标

在 `/client/netpulse` 页面创建巡检目标时，自动巡检建议使用 Compose 服务名：

```json
{
  "name": "本地健康检查",
  "target_url": "http://app:8001/api/v1/config/health",
  "docker_service": "app",
  "enabled": true,
  "interval_seconds": 60
}
```

不要默认写：

```text
http://localhost:8001/api/v1/config/health
```

原因：

- 手动诊断在 app 容器里执行时，`localhost` 是 app。
- 自动巡检在 celery-worker 容器里执行时，`localhost` 是 celery-worker。
- Compose 服务名 `app` 才能稳定指向 FastAPI 应用容器。

## 12. 查看日志

查看 app 日志：

```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml logs app --tail 100
```

查看 worker 日志：

```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml logs celery-worker --tail 100
```

查看 beat 日志：

```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml logs celery-beat --tail 100
```

## 13. 常见问题处理

### 13.1 `.env not found`

原因：没有创建 `.env`。

解决：

```bash
cp .env.example .env
```

### 13.2 `Permission denied /var/run/docker.sock`

原因：`DOCKER_GID` 不对。

解决：

```bash
stat -c '%g' /var/run/docker.sock
nano .env
docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d --build --force-recreate app celery-worker
```

### 13.3 自动巡检异常，手动诊断正常

优先检查目标 URL 是否写了 `localhost`。自动巡检建议改成：

```text
http://app:8001/api/v1/config/health
```

### 13.4 DeepSeek 没生效

检查容器内环境变量：

```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml exec app printenv | grep LLM
```

正常应看到：

```text
LLM_PROVIDER=openai_compatible
LLM_BASE_URL=https://api.deepseek.com
LLM_MODEL=deepseek-chat
```

如果修改了 `.env`，需要重建容器：

```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d --build --force-recreate app celery-worker celery-beat
```

### 13.5 数据库字段不存在

原因：没有执行迁移。

解决：

```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml exec app alembic upgrade head
```

### 13.6 `.pytest_cache permission denied`

如果在 VMware 共享目录中构建 Docker 时出现：

```text
lstat .pytest_cache: permission denied
```

确认项目 `.dockerignore` 已排除 `.pytest_cache`。如果本地仍有残留，可以在 Windows 文件管理器中删除 `.pytest_cache`，或换到 Linux 原生目录重新 clone。

## 14. 更新 V3 代码

以后 GitHub 上 V3 有更新时：

```bash
cd ~/projects/NetPulseAgentV3
git pull
docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d --build
docker compose -f docker-compose.yml -f docker-compose.dev.yml exec app alembic upgrade head
```

## 15. 停止和清理

停止容器但保留数据：

```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml down
```

停止并删除数据库卷，谨慎使用：

```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml down -v
```

`down -v` 会删除 PostgreSQL 和 Redis 数据，诊断历史、巡检目标、Agent 会话都会丢失。

## 16. 面试讲解部署过程

面试官如果问“你的项目怎么部署”，可以这样回答：

```text
项目从 GitHub 拉取 V3 分支后，在 Ubuntu 中创建 .env，配置数据库、Redis、Docker socket GID 和可选 DeepSeek API。
然后通过 docker compose 同时启动 app、postgres、redis、celery-worker、celery-beat。
启动后执行 alembic upgrade head 初始化数据库表。
最后访问 /client/netpulse 展示手动诊断、定时巡检和 Agent 自然语言诊断。
这个部署过程体现了 Docker Compose 编排、环境变量隔离、数据库迁移和容器间网络访问。
```

## 17. 最小命令汇总

```bash
cd ~
mkdir -p projects
cd projects
git clone -b feat/v3 https://github.com/xuwengjie/NetPulseAgent.git NetPulseAgentV3
cd NetPulseAgentV3

cp .env.example .env
stat -c '%g' /var/run/docker.sock
nano .env

docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d --build
docker compose -f docker-compose.yml -f docker-compose.dev.yml exec app alembic upgrade head

curl http://localhost:8001/api/v1/config/health
```

浏览器访问：

```text
http://Ubuntu-IP:8001/client/netpulse
```
