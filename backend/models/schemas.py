"""
Pydantic 模型定义
用于 API 请求和响应
"""

from pydantic import BaseModel, EmailStr
from typing import Optional
from datetime import datetime


# ==================== 用户相关 ====================

class UserRegister(BaseModel):
    """用户注册请求"""
    username: str
    password: str


class UserLogin(BaseModel):
    """用户登录请求"""
    username: str
    password: str


class TokenResponse(BaseModel):
    """Token 响应"""
    access_token: str
    token_type: str = "bearer"


class UserResponse(BaseModel):
    """用户信息响应"""
    id: int
    username: str
    created_at: datetime

    class Config:
        from_attributes = True


# ==================== 会话相关 ====================

class SessionStartResponse(BaseModel):
    """启动会话响应"""
    session_id: int
    container_id: str
    container_url: str
    status: str
    message: str
    container_ready: bool = True  # 容器是否已就绪


class SessionStatusResponse(BaseModel):
    """会话状态响应"""
    session_id: int
    user_id: int
    container_id: Optional[str]
    container_url: Optional[str]
    status: str
    created_at: datetime
    last_active: datetime

    class Config:
        from_attributes = True


class SessionStopResponse(BaseModel):
    """停止会话响应"""
    message: str
    session_id: int


# ==================== 代码执行相关 ====================

class CodeExecuteRequest(BaseModel):
    """代码执行请求"""
    code: str


class CodeExecuteResponse(BaseModel):
    """代码执行响应（Jupyter 格式）"""
    outputs: list[dict]  # JupyterOutput 列表
    execution_count: Optional[int] = None


# ==================== 文件管理相关 ====================

class FileItem(BaseModel):
    """文件/目录项"""
    name: str
    path: str
    type: str  # "file" 或 "directory"
    size: Optional[int] = None
    modified: Optional[str] = None

    class Config:
        from_attributes = True


class FileListResponse(BaseModel):
    """文件列表响应"""
    files: list[FileItem]
    current_path: str


class FileContentResponse(BaseModel):
    """文件内容响应"""
    path: str
    content: str
    encoding: str = "utf-8"


class FileCreateRequest(BaseModel):
    """创建文件请求"""
    path: str
    content: Optional[str] = ""
    is_directory: bool = False


class FileDeleteRequest(BaseModel):
    """删除文件请求"""
    path: str


class FileUploadResponse(BaseModel):
    """文件上传响应"""
    message: str
    path: str
    size: int

