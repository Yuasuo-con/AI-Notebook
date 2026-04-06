# Notebook Platform Backend

容器化多用户 Notebook 平台后端系统

## 🏗️ 架构说明

本系统采用容器化架构，每个用户拥有独立的 Docker 容器，实现完全隔离的执行环境。

### 核心组件

- **用户管理** (`auth.py`): 用户注册、登录、JWT 鉴权
- **容器管理** (`container_manager.py`): 使用 Docker SDK 管理容器生命周期
- **会话管理** (`session_manager.py`): 管理用户与容器的会话
- **存储管理** (`storage_manager.py`): 管理 Docker Volume 和 S3 同步
- **数据库** (`database.py`): SQLAlchemy + SQLite（可替换为 PostgreSQL）

## 📦 安装

### 1. 安装依赖

```bash
cd backend
pip install -r requirements.txt
```

### 2. 配置环境变量

复制 `.env.example` 为 `.env` 并修改配置：

```bash
cp .env.example .env
```

编辑 `.env` 文件：

```env
SECRET_KEY=your-secret-key-here
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=60
DATABASE_URL=sqlite:///./notebook.db
IDLE_TIMEOUT_MINUTES=30
```

### 3. 准备 Docker 镜像

确保已构建 `notebook-agent:latest` 镜像：

```bash
# TODO: 构建包含 Jupyter Kernel 和 Agent 的镜像
docker build -t notebook-agent:latest .
```

镜像要求：
- 暴露端口 8080
- 提供 `/kernel/execute` API 端点
- 提供 `/fs/*` 文件操作 API
- 支持环境变量 `AUTH_TOKEN` 和 `USER_ID`

## 🚀 运行

```bash
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

## 📡 API 文档

启动后访问：
- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc

## 🔑 API 使用示例

### 1. 注册用户

```bash
curl -X POST "http://localhost:8000/register" \
  -H "Content-Type: application/json" \
  -d '{
    "username": "testuser",
    "password": "test123"
  }'
```

### 2. 登录

```bash
curl -X POST "http://localhost:8000/login" \
  -H "Content-Type: application/json" \
  -d '{
    "username": "testuser",
    "password": "test123"
  }'
```

返回：
```json
{
  "access_token": "eyJ...",
  "token_type": "bearer"
}
```

### 3. 启动会话（创建容器）

```bash
curl -X POST "http://localhost:8000/session/start" \
  -H "Authorization: Bearer <token>"
```

返回：
```json
{
  "session_id": 1,
  "container_id": "abc123...",
  "container_url": "http://localhost:12345",
  "status": "active",
  "message": "会话已启动"
}
```

### 4. 执行代码

```bash
curl -X POST "http://localhost:8000/notebook/run" \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{
    "code": "print(\"Hello, World!\")"
  }'
```

### 5. 查看会话状态

```bash
curl -X GET "http://localhost:8000/session/status" \
  -H "Authorization: Bearer <token>"
```

### 6. 停止会话

```bash
curl -X POST "http://localhost:8000/session/stop" \
  -H "Authorization: Bearer <token>"
```

**注意**：停止容器后，Volume 会保留，用户数据不会丢失。

### 7. 查看存储信息

```bash
# 列出 Volume 中的文件
curl -X GET "http://localhost:8000/storage/list" \
  -H "Authorization: Bearer <token>"

# 获取 Volume 详细信息
curl -X GET "http://localhost:8000/storage/info" \
  -H "Authorization: Bearer <token>"
```

## 🔄 工作流程

1. **用户首次登录** → 调用 `/session/start`
   - 自动创建 Docker Volume（`user_{user_id}_vol`）
   - Volume 挂载到容器的 `/home/notebook` 目录
   - 启动容器
   - 从 S3 恢复数据（如果存在，可选）
   - 记录会话到数据库

2. **执行代码** → 调用 `/notebook/run`
   - 查找用户容器
   - 代理请求到容器内的 `/kernel/execute`
   - 更新最后活跃时间
   - **所有数据自动保存到 Volume**

3. **停止会话** → 调用 `/session/stop`
   - 停止容器
   - **Volume 保留，数据不会丢失**
   - 更新数据库状态

4. **空闲超时** → 后台任务自动处理
   - 检查 `last_active` 时间
   - 超过 30 分钟自动：
     - 同步数据到 S3（可选）
     - 停止容器
     - **Volume 保留**
     - 更新数据库状态

5. **用户再次登录** → 调用 `/session/start`
   - 检测到已有 Volume，自动复用
   - 创建新容器并挂载现有 Volume
   - **数据自动恢复**（无需 S3）
   - 从 S3 恢复增量数据（如果存在，可选）

## 💾 存储管理

### Docker Volume 机制

- **每个用户拥有独立的 Volume**：`user_{user_id}_vol`
- **Volume 挂载路径**：容器内的 `/home/notebook`
- **数据持久化**：容器停止或销毁后，Volume 保留，数据不丢失
- **自动复用**：用户再次登录时，自动挂载现有 Volume

### Volume 路径

- **主机路径**：`/var/lib/docker/volumes/user_{user_id}_vol/_data`
- **容器路径**：`/home/notebook`

### 存储 API

- `GET /storage/list` - 列出用户 Volume 中的文件
- `GET /storage/info` - 获取 Volume 详细信息

## 🗄️ 数据库

默认使用 SQLite，生产环境建议使用 PostgreSQL。

### 表结构

**users**
- id: 主键
- username: 用户名（唯一）
- hashed_password: 加密密码
- created_at: 创建时间

**sessions**
- id: 主键
- user_id: 用户 ID（外键）
- container_id: 容器 ID
- container_url: 容器访问 URL
- status: 状态（active/stopped/idle）
- created_at: 创建时间
- last_active: 最后活跃时间

## 🔐 安全说明

- 使用 bcrypt 加密密码
- JWT token 用于身份验证
- 容器间完全隔离
- 每个容器有独立的认证 token

## 📝 TODO

- [ ] 实现真实的 S3/MinIO 同步逻辑
- [ ] 支持 Kubernetes 部署
- [ ] 添加容器健康检查端点
- [ ] 实现容器资源限制
- [ ] 添加日志聚合
- [ ] 支持多语言 Kernel
- [ ] 实现文件上传/下载 API

## 🐛 故障排查

### Docker 连接失败

确保 Docker daemon 正在运行：

```bash
docker ps
```

### 镜像不存在

构建或拉取 `notebook-agent:latest` 镜像。

### 端口冲突

容器管理器会自动选择随机端口，如果仍有冲突，检查 Docker 端口映射。

## 📄 许可证

MIT

