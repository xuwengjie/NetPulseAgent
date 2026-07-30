# FastAPI 脚手架项目架构文档

## 概述

FastAPI 脚手架是一个基于 FastAPI 框架的现代化 Web API 模板项目，采用异步架构设计，支持高并发、高性能的 Web 服务开发。

## 核心架构特点

### 双客户端架构模式
- **Client API**（`/api/v1/`）：面向客户端应用的公开接口
- **Backoffice API**（`/api/v1/backoffice/`）：面向管理端的认证接口

### 技术栈
- **Web 框架**：FastAPI 0.115.12
- **数据库**：PostgreSQL（异步 asyncpg + psycopg2-binary）
- **ORM**：SQLAlchemy 2.0.40（异步）
- **缓存/消息队列**：Redis 5.2.1
- **后台任务**：Celery 5.5.1
- **数据校验**：Pydantic 2.11.3
- **认证**：JWT（python-jose 3.4.0）
- **文件存储**：AWS S3（boto3 1.37.34）
- **邮件服务**：SMTP / Brevo API

## 项目目录结构

```
fastapi-template/
├── app/                          # 主应用目录
│   ├── api/                      # API 路由层
│   │   ├── client/v1/            # 客户端 API v1
│   │   ├── backoffice/v1/        # 后台管理 API v1
│   │   └── docs_export.py        # API 文档导出
│   ├── core/                     # 核心系统配置
│   │   ├── config.py             # 环境配置
│   │   ├── celery_app.py         # Celery 配置
│   │   ├── log_config.py         # 日志配置
│   │   └── security.py           # 安全配置
│   ├── configs/                  # 应用配置定义
│   │   ├── client_swagger_config.py    # 客户端 Swagger 配置
│   │   ├── backoffice_swagger_config.py # 后台 Swagger 配置
│   │   └── docs_apps.py          # 文档应用配置
│   ├── route/                    # 路由管理
│   │   ├── route.py              # 主路由配置
│   │   └── router_registry.py    # 路由注册中心
│   ├── db/                       # 数据库层
│   │   ├── base.py               # 数据库连接（懒加载）
│   │   ├── session.py            # 会话管理
│   │   └── models.py             # 基础模型
│   ├── models/                   # 数据模型
│   │   ├── user.py               # 用户模型
│   │   ├── admin.py              # 管理员模型
│   │   └── base.py               # 基础模型类
│   ├── schemas/                  # Pydantic 模式
│   │   ├── client/               # 客户端模式
│   │   ├── backoffice/           # 后台模式
│   │   └── response.py           # 统一响应格式
│   ├── services/                 # 业务逻辑层
│   │   ├── client/               # 客户端服务
│   │   ├── backoffice/           # 后台服务
│   │   └── common/               # 通用服务
│   ├── schedule/                 # 定时任务
│   │   ├── jobs/                 # 任务定义
│   │   └── celery_job.py         # Celery 任务
│   ├── common/                   # 公共组件
│   │   └── log_consumer.py       # 日志消费者
│   ├── utils/                    # 工具函数
│   └── exceptions/               # 异常处理
├── migrations/                   # Alembic 数据库迁移
├── logs/                         # 日志文件
├── docs/                         # 项目文档
├── shell/                        # 临时脚本目录
├── docker-compose.yml            # Docker 编排配置
├── docker-compose.dev.yml        # 开发环境配置
├── Dockerfile                    # 容器镜像配置
├── requirements.txt              # Python 依赖
├── main.py                       # 应用入口
└── CLAUDE.md                     # Claude 开发指南
```

## 架构层次

### 1. 路由层（API 层）
- **路径**：`app/api/`
- **职责**：HTTP 请求处理、参数校验、响应格式化
- **特点**：版本化 API（v1）、双客户端支持

### 2. 业务逻辑层（服务层）
- **路径**：`app/services/`
- **职责**：业务逻辑处理、数据转换、事务管理
- **特点**：依赖注入、事务边界管理

### 3. 数据访问层（数据层）
- **路径**：`app/models/`、`app/db/`
- **职责**：数据模型定义、数据库操作
- **特点**：异步 ORM、懒加载引擎、连接池优化

### 4. 配置层（核心层）
- **路径**：`app/core/`
- **职责**：应用配置、安全设置、第三方服务配置
- **特点**：环境变量配置、类型安全

## 核心设计原则

### 1. 依赖注入模式
```python
# 路由层通过依赖注入获取服务
@router.post("/example")
async def example_handler(
    service: ExampleService = Depends(get_example_service),
    db: AsyncSession = Depends(get_db)
):
    result = await service.process_data(db)
    return ApiResponse.success(data=result)
```

### 2. 事务边界管理
```python
# 业务逻辑层管理事务
async def process_data(self, db: AsyncSession):
    async with transaction(db):
        # 业务逻辑写在这里
        pass
```

### 3. 懒加载数据库引擎
```python
# 避免 Alembic 迁移时的导入问题
def get_engine():
    global engine
    if engine is None:
        engine = create_async_engine(...)
    return engine
```

### 4. 统一响应格式
```python
# 所有 API 使用统一响应格式
return ApiResponse.success(data=result)
return ApiResponse.failed(message="错误信息", body_code=400)
```

## 数据库架构

### PostgreSQL 双驱动架构
- **asyncpg**：应用运行时的高性能异步操作
- **psycopg2-binary**：Alembic 迁移的同步操作

### 连接池配置
- **生产环境**：连接池 20，溢出 10，30 分钟回收
- **定时任务**：连接池 5，独立引擎

### 时间字段规范
- 统一使用 `TIMESTAMPTZ` 类型
- 自动时区感知与转换

## 缓存与消息队列

### Redis 架构
- **缓存**：应用数据缓存
- **消息队列**：Celery 任务队列
- **日志聚合**：结构化日志收集

### Celery 任务系统
- **Worker**：后台任务执行
- **Beat**：定时任务调度
- **Flower**：监控面板（可选）

## 安全架构

### JWT 认证
- **Access Token**：30 分钟过期
- **Refresh Token**：7 天过期
- **算法**：HS256

### API 安全
- **CORS 配置**：跨域资源共享控制
- **请求校验**：Pydantic 数据校验
- **异常处理**：统一异常响应格式

## 日志架构

### 结构化日志
- **文件轮转**：按天切分，保留 7 天
- **异步消费**：Redis 队列异步写入
- **分类存储**：应用日志与 SQL 日志分离

### 监控指标
- **健康检查**：`/api/v1/config/health`
- **性能监控**：请求响应时间、错误率
- **资源监控**：数据库连接、Redis 连接状态

## 容器化架构

### Docker 服务
- **fastapi-app**：主应用服务
- **redis**：缓存与消息队列
- **celery-worker**：后台任务处理
- **celery-beat**：定时任务调度
- **nginx**：反向代理（可选）

### 网络架构
- **内部网络**：容器间通过服务名通信
- **端口映射**：通过端口映射对外访问
- **健康检查**：应用级健康状态监控

## 可扩展性设计

### 横向扩展
- **无状态设计**：应用服务可横向扩展
- **会话存储**：Redis 集中式会话管理
- **负载均衡**：Nginx 反向代理支持

### 模块化扩展
- **版本化 API**：支持多版本共存
- **插件化服务**：模块化服务层设计
- **配置管理**：统一环境变量配置

## 性能优化

### 数据库优化
- **连接池**：预配置连接池大小
- **查询优化**：异步查询与批量操作
- **索引策略**：基于业务查询模式的索引设计

### 缓存策略
- **数据缓存**：热点数据 Redis 缓存
- **查询缓存**：复杂查询结果缓存
- **会话缓存**：用户会话信息缓存

### 异步处理
- **异步 I/O**：全异步数据库与网络操作
- **后台任务**：长耗时任务异步处理
- **事件驱动**：基于事件的异步架构

## 开发与部署

### 开发环境
- **热重载**：代码变更自动重载
- **容器化开发**：Docker 统一开发环境
- **调试支持**：完整的错误堆栈与日志

### 生产部署
- **容器部署**：Docker Compose 生产配置
- **环境隔离**：开发/生产环境配置分离
- **自动化部署**：CI/CD 流水线支持

本架构设计确保了项目的可维护性、可扩展性与高性能，同时提供完整的开发与运维支持。
