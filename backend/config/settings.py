"""
应用配置
"""

import os
from dotenv import load_dotenv

load_dotenv()

# 数据库配置
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./notebook.db")

# JWT 配置
SECRET_KEY = os.getenv("SECRET_KEY", "changeme-in-production-use-strong-random-key")
ALGORITHM = os.getenv("ALGORITHM", "HS256")
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "60"))

# Docker 配置
DOCKER_IMAGE_NAME = os.getenv("DOCKER_IMAGE_NAME", "notebook-agent:latest")
USE_BIND_MOUNT = os.getenv("USE_BIND_MOUNT", "true").lower() in ("1", "true", "yes")
BIND_MOUNT_BASE = os.getenv("BIND_MOUNT_BASE", "/home/cax/notebook_data")
CONTAINER_MOUNT_POINT = os.getenv("CONTAINER_MOUNT_POINT", "/home/notebook")

# 会话配置
IDLE_TIMEOUT_MINUTES = int(os.getenv("IDLE_TIMEOUT_MINUTES", "15"))

# 代码执行超时配置（秒）
# 对于长时间运行的代码（如模型训练），建议设置为较大的值
CODE_EXECUTION_TIMEOUT = int(os.getenv("CODE_EXECUTION_TIMEOUT", "3600"))  # 默认 1 小时

# AI 配置
KIMI_API_KEY = os.getenv("KIMI_API_KEY", "")
KIMI_API_BASE = os.getenv("KIMI_API_BASE", "https://api.moonshot.cn/v1")
KIMI_MODEL = os.getenv("KIMI_MODEL", "moonshot-v1-8k")

# Hunyuan（OpenAI 兼容）配置
HUNYUAN_API_KEY = os.getenv("HUNYUAN_API_KEY", "sk-tUINialmooJbRlIlfrRqcj2WQllISBrac75Pew0vMeIhhNAq")
HUNYUAN_OPENAI_BASE = os.getenv("HUNYUAN_OPENAI_BASE", "https://api.hunyuan.cloud.tencent.com/v1")
HUNYUAN_CHAT_MODEL = os.getenv("HUNYUAN_CHAT_MODEL", "hunyuan-t1-latest")
HUNYUAN_EMBEDDING_MODEL = os.getenv("HUNYUAN_EMBEDDING_MODEL", "hunyuan-embedding")

# CORS 配置
CORS_ORIGINS = os.getenv("CORS_ORIGINS", "*").split(",")

