# FastAPI 脚手架开发框架指南

## 开发环境要求

### 基础环境
- **Python**：3.12+
- **PostgreSQL**：13+
- **Redis**：7+
- **Docker**：20.10+
- **Docker Compose**：2.0+

### 推荐开发工具
- **IDE**：VS Code / PyCharm
- **API 测试**：Postman / Insomnia
- **数据库管理**：pgAdmin / DBeaver
- **Redis 管理**：RedisInsight

## 项目初始化

### 1. 虚拟环境搭建

```bash
# 创建虚拟环境
python -m venv venv

# 激活虚拟环境
# Linux/Mac
source venv/bin/activate
# Windows
venv\Scripts\activate

# 安装依赖
pip install -r requirements.txt
```

### 2. 环境配置

```bash
# 复制环境文件
cp .env.example .env

# 编辑环境变量
vim .env
```

必要配置项：
```env
ENV=development
POSTGRES_HOST=localhost
POSTGRES_USER=postgres
POSTGRES_PASSWORD=postgres
POSTGRES_DB=app
REDIS_HOST=redis
REDIS_PORT=6379
SECRET_KEY=your-secret-key
```

### 3. 数据库初始化

```bash
# 启动 PostgreSQL（使用 Docker）
docker run -d --name postgres-dev \
  -e POSTGRES_USER=postgres \
  -e POSTGRES_PASSWORD=postgres \
  -e POSTGRES_DB=app \
  -p 5432:5432 postgres:15

# 运行数据库迁移
alembic upgrade head
```

### 4. 启动开发服务器

```bash
# 启动开发服务器
python main.py

# 或直接使用 uvicorn
uvicorn main:app --reload --host 0.0.0.0 --port 8001
```

## 开发工作流

### 代码结构规范

#### 1. API 路由开发

**文件位置**：`app/api/{client|backoffice}/v1/`

```python
# 示例：app/api/client/v1/users.py
from fastapi import APIRouter, Depends
from app.schemas.response import ApiResponse
from app.services.client.user_service import UserService

router = APIRouter()

@router.get("/users")
async def get_users(
    service: UserService = Depends(get_user_service)
):
    users = await service.get_all_users()
    return ApiResponse.success(data=users)
```

#### 2. 服务层开发

**文件位置**：`app/services/{client|backoffice}/`

```python
# 示例：app/services/client/user_service.py
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.user import User

class UserService:
    async def get_all_users(self, db: AsyncSession):
        # 业务逻辑实现
        result = await db.execute(select(User))
        return result.scalars().all()
```

#### 3. 数据模型开发

**文件位置**：`app/models/`

```python
# 示例：app/models/user.py
from sqlalchemy import Column, Integer, String, DateTime
from app.models.base import BaseModel

class User(BaseModel):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True)
    username = Column(String(50), unique=True, nullable=False)
    email = Column(String(100), unique=True, nullable=False)
    created_at = Column(DateTime, nullable=False)
```

#### 4. Schema 定义

**文件位置**：`app/schemas/{client|backoffice}/`

```python
# 示例：app/schemas/client/user.py
from pydantic import BaseModel, EmailStr
from datetime import datetime

class UserCreate(BaseModel):
    username: str
    email: EmailStr

class UserResponse(BaseModel):
    id: int
    username: str
    email: str
    created_at: datetime

    class Config:
        from_attributes = True
```

### 路由注册

#### 1. 将路由添加到注册中心

**文件**：`app/route/router_registry.py`

```python
def get_client_routes():
    return [
        RouteConfig("app.api.client.v1.demo", "/demo", ["client-demo"]),
        RouteConfig("app.api.client.v1.users", "/users", ["client-users"]),  # 新路由
        # ... 其他路由
    ]
```

#### 2. 更新 Swagger 配置

**文件**：`app/configs/client_swagger_config.py`

```python
CLIENT_OPENAPI_TAGS = [
    {
        "name": "client-users",
        "description": "用户管理端点",
        "externalDocs": {
            "description": "用户 API 文档",
            "url": "https://fastapi.tiangolo.com/tutorial/",
        },
    },
    # ... 其他标签
]
```

## 数据库操作

### 迁移管理

```bash
# 创建新迁移
alembic revision --autogenerate -m "add user table"

# 应用迁移
alembic upgrade head

# 回退迁移
alembic downgrade -1

# 查看迁移历史
alembic history

# 查看当前版本
alembic current
```

### 数据库会话管理

```python
# 在服务层中
from app.db.session import get_db

async def create_user(self, user_data: UserCreate, db: AsyncSession):
    async with transaction(db):
        user = User(**user_data.dict())
        db.add(user)
        await db.commit()
        await db.refresh(user)
        return user
```

## 测试

### 单元测试

**文件位置**：`tests/`

```python
# 示例：tests/test_user_service.py
import pytest
from app.services.client.user_service import UserService

@pytest.mark.asyncio
async def test_create_user():
    service = UserService()
    user_data = {"username": "test", "email": "test@example.com"}

    user = await service.create_user(user_data)
    assert user.username == "test"
```

### API 测试

```python
# 示例：tests/test_user_api.py
from fastapi.testclient import TestClient
from app.route.route import create_app

def test_get_users():
    app = create_app()
    client = TestClient(app)

    response = client.get("/api/v1/users")
    assert response.status_code == 200
```

### 运行测试

```bash
# 安装测试依赖
pip install pytest pytest-asyncio httpx

# 运行所有测试
pytest

# 运行并生成覆盖率报告
pytest --cov=app tests/

# 运行指定测试文件
pytest tests/test_user_api.py
```

## 后台任务

### Celery 任务开发

**文件位置**：`app/schedule/jobs/`

```python
# 示例：app/schedule/jobs/email_tasks.py
from celery import shared_task

@shared_task
def send_welcome_email(user_email: str):
    # 邮件发送逻辑
    print(f"Sending welcome email to {user_email}")
    return f"Email sent to {user_email}"
```

### 启动后台服务

```bash
# 启动 Celery worker
celery -A app.core.celery_app worker --loglevel=info

# 启动 Celery beat（定时调度）
celery -A app.core.celery_app beat --loglevel=info

# 使用 Flower 监控
celery -A app.core.celery_app flower
```

## 开发最佳实践

### 代码风格

1. **遵循 PEP 8** 规范
2. **所有函数添加类型注解**
3. **公开方法添加文档字符串**
4. **使用有意义的变量名**

```python
# 好的示例
async def get_user_by_id(user_id: int, db: AsyncSession) -> Optional[User]:
    """
    通过 ID 查询用户。

    Args:
        user_id: 用户唯一标识
        db: 数据库会话

    Returns:
        找到则返回 User 对象，否则返回 None
    """
    result = await db.execute(select(User).where(User.id == user_id))
    return result.scalar_one_or_none()
```

### 错误处理

```python
from app.exceptions.http_exceptions import APIException

async def get_user_by_id(user_id: int, db: AsyncSession) -> User:
    user = await db.get(User, user_id)
    if not user:
        raise APIException(
            status_code=404,
            code=404001,
            detail="User not found"
        )
    return user
```

### 日志记录

```python
import logging

logger = logging.getLogger(__name__)

async def process_user_data(user_data: dict):
    logger.info(f"Processing user data for {user_data.get('username')}")
    try:
        # 处理数据
        pass
    except Exception as e:
        logger.error(f"Error processing user data: {e}")
        raise
```

## Docker 开发

### 使用 Docker Compose 开发

```bash
# 启动所有服务
docker-compose -f docker-compose.dev.yml up -d

# 查看日志
docker-compose logs -f fastapi-app

# 进入应用容器
docker-compose exec fastapi-app bash

# 重新构建容器
docker-compose up -d --build
```

### 容器化开发

```dockerfile
# 开发 Dockerfile 示例
FROM python:3.12-slim

WORKDIR /app

# 安装依赖
COPY requirements.txt .
RUN pip install -r requirements.txt

# 复制应用代码
COPY . .

# 启动开发服务器
CMD ["python", "main.py"]
```

## API 文档

### 访问文档

开发环境地址：
- **根导航**：http://localhost:8001/
- **客户端 API 文档**：http://localhost:8001/client/docs
- **后台 API 文档**：http://localhost:8001/backoffice/docs

### 自定义文档

编辑 Swagger 配置：
- **客户端 API**：`app/configs/client_swagger_config.py`
- **后台 API**：`app/configs/backoffice_swagger_config.py`

## 性能监控

### 健康检查

监控应用健康状态：
```bash
curl http://localhost:8001/api/v1/config/health
```

### 日志监控

查看应用日志：
```bash
# 查看容器日志
docker-compose logs -f fastapi-app

# 查看日志文件
tail -f logs/app.log
```

## 调试

### 开发调试

1. **使用 IDE 调试器**设置断点
2. **添加 print 语句**快速调试
3. **查看 `logs/` 目录**中的日志
4. **使用 Swagger UI** 测试 API

### 常见问题

#### 数据库连接问题
```bash
# 检查 PostgreSQL 状态
docker ps | grep postgres

# 检查连接
psql -h localhost -U postgres -d app
```

#### Redis 连接问题
```bash
# 检查 Redis 状态
docker ps | grep redis

# 测试 Redis 连接
redis-cli -h localhost -p 6379 ping
```

## 部署准备

### 生产检查清单

1. **环境变量**：设置生产环境值
2. **数据库**：运行迁移
3. **静态文件**：收集并优化
4. **依赖**：在 requirements.txt 中锁定版本
5. **安全**：检查安全设置
6. **性能**：针对生产环境优化

### 环境相关配置

```python
# app/core/config.py
class Settings(BaseSettings):
    ENV: str = "development"

    @property
    def is_production(self) -> bool:
        return self.ENV == "production"

    @property
    def log_level(self) -> str:
        return "INFO" if self.is_production else "DEBUG"
```

本开发框架指南为使用 FastAPI 脚手架项目进行开发提供了全面的基础。
