# FastAPI 脚手架 - 分离式 Swagger UI 使用指南

## 概述

FastAPI 脚手架项目提供分离式 API 文档，为客户端 API 和后台管理 API 分别提供独立的 Swagger 界面和 OpenAPI 规范。

## 访问地址

启动项目后，可通过以下地址访问不同的 API 文档：

### 🌐 主入口
- **统一入口**：http://localhost:8001/
- **开发环境**：显示所有可用的文档链接和访问地址
- **生产环境**：隐藏文档导航以增强安全性

### 📱 客户端 API 文档
- **Swagger UI**：http://localhost:8001/client/docs
- **ReDoc**：http://localhost:8001/client/redoc
- **OpenAPI JSON**：http://localhost:8001/client/openapi.json

### 🔧 后台管理 API 文档
- **Swagger UI**：http://localhost:8001/backoffice/docs
- **ReDoc**：http://localhost:8001/backoffice/redoc
- **OpenAPI JSON**：http://localhost:8001/backoffice/openapi.json

### 📥 JSON 文档导出（用于 API 管理工具）
- **导出信息页**：http://localhost:8001/api-docs/
- **客户端 API JSON**：http://localhost:8001/api-docs/client.json
- **后台 API JSON**：http://localhost:8001/api-docs/backoffice.json

## 功能特性

### 📝 分离式文档
- ✅ 客户端与后台 API 完全独立的文档
- ✅ 独立的接口分组与描述
- ✅ 针对性的使用指南与认证说明

### 🔒 环境安全控制
- ✅ 开发环境：完整的文档导航与访问指引
- ✅ 生产环境：隐藏文档导航，避免 API 路径暴露
- ✅ 智能环境检测：基于 ENV 环境变量自动控制

### 🔐 智能认证配置
- ✅ 客户端 API：无需认证，直接测试
- ✅ 后台 API：自动 JWT 认证配置，只需登录一次

### 📤 多格式导出
- ✅ OpenAPI 3.0.2 标准格式
- ✅ 支持导入 Postman、Insomnia、ApiPost、Apifox 等工具
- ✅ 一键下载 JSON 文档

## 使用说明

### 1. 启动服务
```bash
# 进入项目目录
cd /path/to/fastapi-template

# 激活虚拟环境
source venv/bin/activate

# 安装依赖（如需要）
pip install -r requirements.txt

# 启动开发服务器（注意端口为 8001）
python main.py
```

### 2. 访问文档首页
打开浏览器访问：http://localhost:8001/

你将看到所有可用的文档链接。

### 3. 测试客户端 API

#### 直接访问客户端文档
1. 访问：http://localhost:8001/client/docs
2. 无需认证，直接测试所有客户端接口
3. 包含的接口模块：
   - **client-demo**：演示接口
   - **client-config**：配置接口
   - **client-aws**：AWS S3 存储接口

### 4. 测试后台管理 API

#### 访问后台文档
1. 访问：http://localhost:8001/backoffice/docs
2. 包含的接口模块：
   - **backoffice-auth**：认证管理
   - **backoffice-admin**：管理员管理
   - **backoffice-aws**：AWS 管理接口

#### JWT 认证设置
1. **获取 Token**：
   - 找到 `backoffice-auth` 分组
   - 点击 `/api/v1/backoffice/auth/login`
   - 输入登录信息并执行
   - 复制返回的 `access_token`

2. **设置认证**：
   - 点击右上角的 🔒 **Authorize** 按钮
   - 在 `BearerAuth` 输入框中填入：`Bearer your-token`
   - 点击 **Authorize**
   - 点击 **Close**

3. **测试认证接口**：
   - 此时所有需要认证的接口都会自动携带认证头
   - 除 `/login` 接口外，其余后台接口都需要认证

### 5. 导出 API 文档到管理工具

#### 获取 OpenAPI JSON 文档
1. **查看导出说明**：http://localhost:8001/api-docs/
2. **下载客户端 API**：http://localhost:8001/api-docs/client.json
3. **下载后台 API**：http://localhost:8001/api-docs/backoffice.json

#### 导入常用工具

**Postman 导入**：
1. 打开 Postman
2. 点击 **Import** 按钮
3. 选择 **Upload Files**
4. 选择下载的 JSON 文件
5. 点击 **Import**

**Insomnia 导入**：
1. 打开 Insomnia
2. 选择 **Import/Export** > **Import Data**
3. 选择下载的 JSON 文件
4. 点击 **Scan** 然后 **Import**

**ApiPost 导入**：
1. 打开 ApiPost
2. 选择 **Import** > **OpenAPI**
3. 选择下载的 JSON 文件
4. 完成导入

**Apifox 导入**：
1. 打开 Apifox
2. 选择 **Import** > **从 URL/文件导入**
3. 选择 **OpenAPI 格式**
4. 选择下载的 JSON 文件
5. 完成导入

## 接口分组说明

### 客户端 API（Client）

#### client-demo
- 演示功能接口
- 无需认证
- 用于功能测试与演示

#### client-config
- 客户端配置相关接口
- 无需认证
- 获取系统配置信息

#### client-aws
- AWS S3 上传功能
- 无需认证
- 文件上传与云存储操作

### 后台管理 API（Backoffice）

#### backoffice-auth
- **登录**（`/login`）- 无需认证
- **刷新 Token**（`/refresh`）- 需要认证
- **登出**（`/logout`）- 需要认证

#### backoffice-admin
- 管理员账户管理
- 全部需要 JWT 认证
- CRUD 操作接口
- 密码管理功能

#### backoffice-aws
- AWS S3 管理接口
- 需要 JWT 认证
- 文件管理与权限控制

## 环境控制

### 开发环境（ENV=development）
- **完整导航**：根路径显示完整的 API 文档导航
- **全部功能可用**：所有文档端点均可访问
- **开发友好**：便于访问所有 API 测试功能

### 生产环境（ENV=production）
- **隐藏导航**：根路径不显示文档导航
- **安全增强**：防止内部 API 结构暴露
- **直接访问**：文档仍可通过直接 URL 访问（需域名层面控制）

### 预览环境（ENV=preview）
- **与开发环境相同**：提供完整的文档访问用于测试
- **上线前测试**：安全的最终测试环境

## 技术架构

### 分离式文档应用
- **设计原则**：每个 API 域拥有独立的 FastAPI 应用
- **优势**：独立配置、安全隔离、文档定制
- **实现方式**：通过 `mount` 方法挂载到主应用

### 路由注册系统
- **统一管理**：使用路由注册中心统一管理
- **避免重复**：主应用与文档应用共享路由配置
- **动态加载**：运行时动态加载路由配置

### 安全考量
- **环境隔离**：生产环境隐藏文档导航
- **认证控制**：后台 API 强制 JWT 认证
- **访问控制**：通过 CORS 与环境变量控制访问

## 故障排查

### 常见问题

#### 1. 404 错误
- **问题**：访问文档 URL 返回 404
- **原因**：可能处于生产环境或路由配置错误
- **解决**：检查环境变量 `ENV` 设置

#### 2. 认证失败
- **问题**：后台 API 无法认证
- **原因**：JWT token 格式错误或已过期
- **解决**：重新获取 token，检查格式

#### 3. CORS 错误
- **问题**：跨域访问被拦截
- **原因**：CORS 配置限制
- **解决**：检查 `ALLOWED_ORIGINS` 配置

### 调试方法

#### 检查服务状态
```bash
# 检查应用健康状态
curl http://localhost:8001/api/v1/config/health

# 检查环境信息（仅开发环境）
curl http://localhost:8001/
```

#### 验证路由配置
```bash
# 查看可用路由
curl -s http://localhost:8001/client/openapi.json | jq '.paths | keys'
```

#### 测试认证
```bash
# 获取认证 token（需要有效凭证）
curl -X POST http://localhost:8001/api/v1/backoffice/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username":"admin","password":"password"}'
```

## 常见问题

### Q1：为什么要分离文档？
- ✅ **职责分离**：客户端与后台 API 服务于不同的用户群体
- ✅ **权限隔离**：防止客户端开发者看到敏感的后台接口
- ✅ **文档清晰**：每份文档只展示相关接口，提升可读性
- ✅ **便于导入**：可分别导入不同的 API 管理工具

### Q2：缺少依赖怎么办？
```bash
# 安装项目依赖
pip install -r requirements.txt

# 如果缺少特定包
pip install bleach  # 示例
```

### Q3：认证配置不生效？
- 确认访问的是后台文档地址：`/backoffice/docs`
- 检查 token 格式：必须包含 "Bearer " 前缀
- 确认 token 未过期
- 尝试重新登录获取新 token

### Q4：无法访问文档？
- 确认服务在正确端口启动（默认 8001）
- 检查防火墙设置
- 确认虚拟环境已激活
- 查看日志中的错误信息

### Q5：JSON 导出文件有什么用？
- **API 测试工具**：Postman、Insomnia、ApiPost、Apifox 等
- **代码生成**：生成多种语言的 SDK
- **文档生成**：生成其他格式的 API 文档
- **API 网关**：导入 API 网关进行管理

### Q6：生产环境如何访问文档？
- **根导航**：生产环境根路径不显示文档导航
- **直接访问**：仍可通过完整 URL 访问
- **安全控制**：建议在 Nginx/网关层控制文档访问
- **环境变量**：通过 `ENV=production` 控制隐藏根导航

## 技术特性

### FastAPI 脚手架特色功能
- 🔒 **JWT 认证**：完整的用户认证与权限管理
- ☁️ **AWS 集成**：S3 文件上传与管理功能
- 📧 **邮件系统**：支持多种邮件服务提供商
- 🎯 **缓存系统**：Redis 缓存优化性能
- 📊 **数据库**：PostgreSQL 异步操作
- ⚡ **异步任务**：Celery 后台任务处理

### 分离式文档优势
- 📱 **客户端专属**：展示公开 API，无认证复杂度
- 🔧 **后台专属**：完整管理功能，含认证配置
- 📤 **导出友好**：JSON 格式支持各类 API 工具
- 🎯 **开发便捷**：分工清晰，测试高效

---

📚 **相关链接**：
- [FastAPI 官方文档](https://fastapi.tiangolo.com/)
- [OpenAPI 规范](https://swagger.io/specification/)
- [Swagger UI 文档](https://swagger.io/tools/swagger-ui/)
