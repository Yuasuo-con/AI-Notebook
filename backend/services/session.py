"""
会话管理模块
负责用户与容器的会话逻辑
"""

import logging
from typing import Optional, Dict
from datetime import datetime, timedelta
from sqlalchemy.orm import Session
from db.database import Session as DBSession, User
from services.container import ContainerManager
from services.storage import StorageManager
from config.settings import IDLE_TIMEOUT_MINUTES

logger = logging.getLogger(__name__)


class SessionManager:
    """会话管理器"""
    
    def __init__(
        self,
        db: Session,
        container_manager: ContainerManager,
        storage_manager: StorageManager
    ):
        """
        初始化会话管理器
        
        Args:
            db: 数据库会话
            container_manager: 容器管理器
            storage_manager: 存储管理器
        """
        self.db = db
        self.container_manager = container_manager
        self.storage_manager = storage_manager
    
    def start_session(self, user_id: int) -> Dict:
        """
        启动用户会话（创建或复用容器）
        
        Args:
            user_id: 用户 ID
            
        Returns:
            会话信息字典
        """
        # 检查是否已有活跃会话
        existing_session = self.db.query(DBSession).filter(
            DBSession.user_id == user_id,
            DBSession.status == "active"
        ).first()
        
        if existing_session:
            # 检查容器是否还在运行
            if existing_session.container_id:
                is_healthy = self.container_manager.check_health(existing_session.container_id)
                if is_healthy:
                    # 更新最后活跃时间
                    existing_session.last_active = datetime.utcnow()
                    self.db.commit()
                    logger.info(f"复用用户 {user_id} 的现有会话 (容器: {existing_session.container_id[:12]})")
                    # 容器已通过健康检查，验证容器是否就绪（通过健康检查端点）
                    if existing_session.container_url:
                        import httpx
                        try:
                            with httpx.Client(timeout=2.0) as client:
                                response = client.get(f"{existing_session.container_url}/health")
                                if response.status_code == 200:
                                    result = response.json()
                                    if result.get("status") == "healthy":
                                        return {
                                            "session_id": existing_session.id,
                                            "container_id": existing_session.container_id,
                                            "container_url": existing_session.container_url,
                                            "status": existing_session.status,
                                            "container_ready": True
                                        }
                        except Exception as e:
                            logger.warning(f"容器健康检查失败: {e}，将重新创建")
                    
                    # 容器未就绪，继续创建新会话
                    logger.warning(f"容器 {existing_session.container_id[:12]} 未就绪，将重新创建")
                else:
                    # 容器已停止，更新状态
                    existing_session.status = "stopped"
                    self.db.commit()
        
        # 创建新会话
        try:
            # 1. 确保 Volume 存在（如果不存在则创建，如果存在则复用）
            self.storage_manager.ensure_volume(user_id)
            
            # 2. 获取 Volume 挂载配置
            mount_config = self.storage_manager.get_mount_config(user_id)
            
            # 3. 创建容器（自动挂载 Volume）
            container_info = self.container_manager.create_container(user_id, mount_config)
            
            # 4. 从 S3 恢复数据（如果存在，可选功能）
            # 注意：由于数据已持久化在 Volume 中，S3 同步为可选功能
            self.storage_manager.sync_from_s3(user_id, container_info["container_id"])
            
            # 4. 创建数据库记录
            if existing_session:
                # 更新现有会话
                existing_session.container_id = container_info["container_id"]
                existing_session.container_url = container_info["container_url"]
                existing_session.status = "active"
                existing_session.last_active = datetime.utcnow()
                self.db.commit()
                self.db.refresh(existing_session)
                session_id = existing_session.id
            else:
                # 创建新会话
                new_session = DBSession(
                    user_id=user_id,
                    container_id=container_info["container_id"],
                    container_url=container_info["container_url"],
                    status="active"
                )
                self.db.add(new_session)
                self.db.commit()
                self.db.refresh(new_session)
                session_id = new_session.id
            
            logger.info(f"为用户 {user_id} 创建新会话 (容器: {container_info['container_id'][:12]}, 会话ID: {session_id})")
            
            return {
                "session_id": session_id,
                "container_id": container_info["container_id"],
                "container_url": container_info["container_url"],
                "status": "active",
                "container_ready": True  # 容器已在 create_container 中等待就绪
            }
            
        except Exception as e:
            self.db.rollback()
            logger.error(f"启动会话失败: {e}")
            raise
    
    def stop_session(self, user_id: int) -> bool:
        """
        停止用户会话
        
        Args:
            user_id: 用户 ID
            
        Returns:
            是否成功
        """
        session = self.db.query(DBSession).filter(
            DBSession.user_id == user_id,
            DBSession.status == "active"
        ).first()
        
        if not session or not session.container_id:
            logger.warning(f"用户 {user_id} 没有活跃会话")
            return False
        
        try:
            # 保存容器 ID 用于日志
            container_id = session.container_id
            
            # 1. 同步数据到 S3
            self.storage_manager.sync_to_s3(user_id, container_id)
            
            # 2. 停止容器
            self.container_manager.stop_container(container_id)
            
            # 3. 删除容器（但保留 Volume，用户数据不会丢失）
            self.container_manager.remove_container(container_id)
            
            # 4. 更新数据库状态
            session.status = "stopped"
            session.container_id = None  # 清除容器 ID
            session.container_url = None  # 清除容器 URL
            session.last_active = datetime.utcnow()
            self.db.commit()
            
            logger.info(f"停止并删除用户 {user_id} 的会话 (容器: {container_id[:12]})")
            return True
            
        except Exception as e:
            self.db.rollback()
            logger.error(f"停止会话失败: {e}")
            return False
    
    def get_session_status(self, user_id: int) -> Optional[DBSession]:
        """
        获取用户会话状态
        
        Args:
            user_id: 用户 ID
            
        Returns:
            会话对象或 None
        """
        session = self.db.query(DBSession).filter(
            DBSession.user_id == user_id
        ).order_by(DBSession.created_at.desc()).first()
        
        if session and session.container_id:
            # 检查容器健康状态
            is_healthy = self.container_manager.check_health(session.container_id)
            if not is_healthy and session.status == "active":
                session.status = "stopped"
                self.db.commit()
        
        return session
    
    def update_last_active(self, user_id: int):
        """
        更新用户最后活跃时间
        
        Args:
            user_id: 用户 ID
        """
        session = self.db.query(DBSession).filter(
            DBSession.user_id == user_id,
            DBSession.status == "active"
        ).first()
        
        if session:
            session.last_active = datetime.utcnow()
            self.db.commit()
    
    def cleanup_idle_sessions(self, idle_minutes: int = IDLE_TIMEOUT_MINUTES):
        """
        清理空闲会话（后台任务）
        
        Args:
            idle_minutes: 空闲超时时间（分钟）
        """
        cutoff_time = datetime.utcnow() - timedelta(minutes=idle_minutes)
        
        idle_sessions = self.db.query(DBSession).filter(
            DBSession.status == "active",
            DBSession.last_active < cutoff_time
        ).all()
        
        for session in idle_sessions:
            try:
                logger.info(f"清理空闲会话: 用户 {session.user_id} (最后活跃: {session.last_active})")
                self.stop_session(session.user_id)
            except Exception as e:
                logger.error(f"清理会话失败 (用户 {session.user_id}): {e}")

