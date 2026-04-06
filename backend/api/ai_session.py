"""
AI 会话管理路由
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import List, Optional
import logging

from db.database import get_db, User
from db.auth import get_current_user
from agent.session_manager import get_ai_session_manager
from services.container import ContainerManager
from services.storage import StorageManager
from services.session import SessionManager

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/ai/session", tags=["AI Session"])


async def get_ai_session_manager_for_user(
    current_user: User,
    db: Session
) -> tuple:
    """
    获取用户的 AI 会话管理器
    
    Returns:
        (ai_session_manager, error_response) 元组
        如果成功，error_response 为 None
        如果失败，ai_session_manager 为 None，error_response 为错误响应
    """
    from utils.dependencies import get_container_manager, get_storage_manager
    container_manager = get_container_manager()
    storage_manager = get_storage_manager()
    
    if not container_manager or not storage_manager:
        return None, SessionListResponse(
            status="error",
            data=[],
            message="Docker 服务不可用"
        )
    
    session_mgr = SessionManager(db, container_manager, storage_manager)
    session = session_mgr.get_session_status(current_user.id)
    
    if not session or not session.container_url:
        return None, SessionListResponse(
            status="error",
            data=[],
            message="会话不存在，请先启动会话"
        )
    
    ai_session_manager = get_ai_session_manager(session.container_url, current_user.id)
    return ai_session_manager, None


class SessionInfo(BaseModel):
    """会话信息"""
    session_id: str
    created_at: str
    message_count: int
    title: str


class SessionListResponse(BaseModel):
    """会话列表响应"""
    status: str
    data: List[SessionInfo]
    message: str = ""


class SessionCreateResponse(BaseModel):
    """创建会话响应"""
    status: str
    data: Optional[SessionInfo] = None
    message: str = ""


class SessionResponse(BaseModel):
    """通用会话响应"""
    status: str
    message: str = ""


@router.get("", response_model=SessionListResponse)
async def list_sessions(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    获取所有会话列表
    """
    try:
        # 获取 AI 会话管理器
        ai_session_manager, error_response = await get_ai_session_manager_for_user(current_user, db)
        if error_response:
            return error_response
        
        # 列出所有会话
        sessions = await ai_session_manager.list_sessions()
        
        # 转换为响应格式
        session_infos = [
            SessionInfo(
                session_id=s["session_id"],
                created_at=s["created_at"],
                message_count=s["message_count"],
                title=s["title"]
            )
            for s in sessions
        ]
        
        return SessionListResponse(
            status="ok",
            data=session_infos,
            message=""
        )
        
    except Exception as e:
        logger.error(f"获取会话列表失败: {e}")
        return SessionListResponse(
            status="error",
            data=[],
            message=f"获取会话列表失败: {str(e)}"
        )


@router.post("", response_model=SessionCreateResponse)
async def create_session(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    创建新会话
    """
    try:
        # 获取 AI 会话管理器
        ai_session_manager, error_response = await get_ai_session_manager_for_user(current_user, db)
        if error_response:
            # 转换错误响应类型
            return SessionCreateResponse(
                status="error",
                message=error_response.message
            )
        
        # 创建新会话
        session_data = await ai_session_manager.create_session()
        
        return SessionCreateResponse(
            status="ok",
            data=SessionInfo(
                session_id=session_data["session_id"],
                created_at=session_data["created_at"],
                message_count=0,
                title="新会话"
            ),
            message=""
        )
        
    except Exception as e:
        logger.error(f"创建会话失败: {e}")
        return SessionCreateResponse(
            status="error",
            message=f"创建会话失败: {str(e)}"
        )


@router.delete("/{session_id}", response_model=SessionResponse)
async def delete_session(
    session_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    删除指定会话
    """
    try:
        # 获取 AI 会话管理器
        ai_session_manager, error_response = await get_ai_session_manager_for_user(current_user, db)
        if error_response:
            return SessionResponse(
                status="error",
                message=error_response.message
            )
        
        # 删除会话
        await ai_session_manager.delete_session(session_id)
        
        return SessionResponse(
            status="ok",
            message="会话已删除"
        )
        
    except ValueError as e:
        return SessionResponse(
            status="error",
            message=str(e)
        )
    except Exception as e:
        logger.error(f"删除会话失败: {e}")
        return SessionResponse(
            status="error",
            message=f"删除会话失败: {str(e)}"
        )


@router.delete("/{session_id}/clear", response_model=SessionResponse)
async def clear_session(
    session_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    清空会话内容（保留会话，只清空消息）
    """
    try:
        # 获取 AI 会话管理器
        ai_session_manager, error_response = await get_ai_session_manager_for_user(current_user, db)
        if error_response:
            return SessionResponse(
                status="error",
                message=error_response.message
            )
        
        # 清空会话
        await ai_session_manager.clear_session(session_id)
        
        return SessionResponse(
            status="ok",
            message="会话已清空"
        )
        
    except ValueError as e:
        return SessionResponse(
            status="error",
            message=str(e)
        )
    except Exception as e:
        logger.error(f"清空会话失败: {e}")
        return SessionResponse(
            status="error",
            message=f"清空会话失败: {str(e)}"
        )


@router.get("/{session_id}", response_model=dict)
async def get_session(
    session_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    获取指定会话的详细信息（包括所有消息）
    """
    try:
        # 获取 AI 会话管理器
        ai_session_manager, error_response = await get_ai_session_manager_for_user(current_user, db)
        if error_response:
            return {
                "status": "error",
                "message": error_response.message
            }
        
        # 加载会话
        session_data = await ai_session_manager.load_session(session_id)
        
        if not session_data:
            return {
                "status": "error",
                "message": f"会话不存在: {session_id}"
            }
        
        return {
            "status": "ok",
            "data": session_data,
            "message": ""
        }
        
    except Exception as e:
        logger.error(f"获取会话失败: {e}")
        return {
            "status": "error",
            "message": f"获取会话失败: {str(e)}"
        }

