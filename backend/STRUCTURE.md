# 后端目录结构

## 目录说明

### `/api` - FastAPI 路由
包含所有 API 路由端点：
- `ai_chat.py` - AI 聊天路由（包括流式传输）
- `ai_session.py` - AI 会话管理路由

### `/services` - 服务层
包含核心业务逻辑服务：
- `container.py` - 容器管理服务（Docker 容器创建、停止、健康检查）
- `storage.py` - 存储管理服务（Volume 管理）
- `session.py` - 会话管理服务（用户会话逻辑）

### `/db` - 数据库模块
包含数据库相关代码：
- `database.py` - 数据库配置、模型定义、会话管理
- `auth.py` - 用户认证（注册、登录、JWT 鉴权）

### `/models` - Pydantic 模型
包含所有 API 请求和响应的 Pydantic 模型：
- `schemas.py` - 所有 Pydantic 模型定义

### `/utils` - 工具函数
包含通用工具函数：
- `security.py` - 安全工具（JWT、密码加密）
- `dependencies.py` - 依赖注入工具

### `/config` - 配置
包含应用配置：
- `settings.py` - 所有配置项（从环境变量读取）

### `/agent` - AI 助手模块
包含 AI 相关功能：
- `client.py` - AI 客户端（LLM 调用）
- `session_manager.py` - AI 会话管理器（持久化存储）

## 导入路径示例

```python
# 数据库
from db.database import get_db, User
from db.auth import get_current_user

# 模型
from models.schemas import UserRegister, UserResponse

# 服务
from services.container import ContainerManager
from services.storage import StorageManager
from services.session import SessionManager

# AI 助手
from agent.client import get_ai_client
from agent.session_manager import get_ai_session_manager

# 配置
from config.settings import DATABASE_URL, SECRET_KEY

# 工具
from utils.security import verify_password
from utils.dependencies import get_container_manager
```

