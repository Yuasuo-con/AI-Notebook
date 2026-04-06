"""
AI 会话管理模块
负责 AI 会话的持久化存储和管理
通过容器文件服务 API 访问
"""

import json
import logging
from typing import List, Dict, Optional
from datetime import datetime
import httpx
import uuid

logger = logging.getLogger(__name__)

# AI 会话存储路径（在容器内的 /home/notebook 下）
AI_SESSIONS_DIR = ".ai_sessions"


class AISessionManager:
    """AI 会话管理器（通过容器文件服务 API）"""
    
    def __init__(self, container_url: str, user_id: int):
        """
        初始化 AI 会话管理器
        
        Args:
            container_url: 容器的基础 URL（如 http://localhost:12345）
            user_id: 用户 ID
        """
        self.container_url = container_url
        self.user_id = user_id
        self.fs_base_url = f"{container_url}/fs"
        self.sessions_dir = f"{AI_SESSIONS_DIR}/user_{user_id}"
        self._http_client: Optional[httpx.AsyncClient] = None
    
    def _get_client(self) -> httpx.AsyncClient:
        """获取 HTTP 客户端（单例）"""
        if self._http_client is None:
            timeout = httpx.Timeout(30.0, connect=10.0)
            limits = httpx.Limits(max_keepalive_connections=5, max_connections=10)
            self._http_client = httpx.AsyncClient(timeout=timeout, limits=limits)
        return self._http_client
    
    async def _ensure_sessions_dir(self):
        """确保会话目录存在"""
        try:
            client = self._get_client()
            # 先尝试列出目录，如果成功说明目录已存在
            try:
                response = await client.get(
                    f"{self.fs_base_url}/list",
                    params={"path": self.sessions_dir}
                )
                if response.status_code == 200:
                    logger.debug(f"AI 会话目录已存在: {self.sessions_dir}")
                    return
            except Exception as e:
                logger.debug(f"列出目录失败（可能不存在）: {e}")
            
            # 目录不存在，尝试创建
            # 需要创建父目录路径（.ai_sessions/user_1）
            # 先创建 .ai_sessions 目录
            parent_dir = AI_SESSIONS_DIR
            try:
                response = await client.post(
                    f"{self.fs_base_url}/create",
                    json={
                        "path": parent_dir,
                        "is_directory": True
                    }
                )
                if response.status_code == 200:
                    logger.debug(f"创建父目录: {parent_dir}")
            except Exception as e:
                logger.debug(f"创建父目录可能失败（可能已存在）: {e}")
            
            # 创建用户目录
            response = await client.post(
                f"{self.fs_base_url}/create",
                json={
                    "path": self.sessions_dir,
                    "is_directory": True
                }
            )
            if response.status_code == 200:
                logger.info(f"创建 AI 会话目录: {self.sessions_dir}")
            else:
                logger.warning(f"创建目录可能失败: {response.status_code} - {response.text}")
        except Exception as e:
            logger.error(f"确保会话目录存在失败: {e}")
            # 不抛出异常，因为目录可能已经存在
    
    def _get_session_file_path(self, session_id: str) -> str:
        """获取会话文件路径（相对于 /home/notebook）"""
        return f"{self.sessions_dir}/{session_id}.json"
    
    async def list_sessions(self) -> List[Dict]:
        """
        列出所有会话
        
        Returns:
            会话列表，每个会话包含 session_id, created_at, message_count
        """
        sessions = []
        
        try:
            # 确保目录存在
            await self._ensure_sessions_dir()
            
            # 列出目录中的文件
            client = self._get_client()
            response = await client.get(
                f"{self.fs_base_url}/list",
                params={"path": self.sessions_dir}
            )
            
            if response.status_code != 200:
                logger.warning(f"列出会话目录失败: {response.status_code} - {response.text}")
                return sessions
            
            result = response.json()
            files = result.get("files", [])
            
            # 读取所有 JSON 文件
            for file_info in files:
                if file_info.get("type") == "file" and file_info.get("name", "").endswith(".json"):
                    session_id = file_info["name"].replace(".json", "")
                    try:
                        session_data = await self.load_session(session_id)
                        if session_data:
                            sessions.append({
                                "session_id": session_data.get("session_id", session_id),
                                "created_at": session_data.get("created_at", ""),
                                "message_count": len(session_data.get("messages", [])),
                                "title": self._get_session_title(session_data)
                            })
                    except Exception as e:
                        logger.warning(f"读取会话文件失败 {session_id}: {e}")
                        continue
            
            # 按创建时间倒序排序
            sessions.sort(key=lambda x: x.get("created_at", ""), reverse=True)
            
        except Exception as e:
            logger.error(f"列出会话失败: {e}")
        
        return sessions
    
    def _get_session_title(self, session_data: Dict) -> str:
        """从会话数据中提取标题（使用第一条用户消息）"""
        messages = session_data.get("messages", [])
        for msg in messages:
            if msg.get("role") == "user":
                content = msg.get("content", "")
                # 取前50个字符作为标题
                title = content[:50].replace('\n', ' ').strip()
                return title if title else "新会话"
        return "新会话"
    
    async def load_session(self, session_id: str) -> Optional[Dict]:
        """
        加载指定会话
        
        Args:
            session_id: 会话 ID
        
        Returns:
            会话数据，如果不存在则返回 None
        """
        file_path = self._get_session_file_path(session_id)
        
        try:
            client = self._get_client()
            response = await client.get(
                f"{self.fs_base_url}/read",
                params={"path": file_path}
            )
            
            if response.status_code == 200:
                result = response.json()
                content = result.get("content", "")
                if content:
                    return json.loads(content)
            elif response.status_code == 404:
                logger.debug(f"会话文件不存在: {file_path}")
                return None
            else:
                logger.warning(f"读取会话文件失败: {response.status_code} - {response.text}")
                return None
                
        except json.JSONDecodeError as e:
            logger.error(f"解析会话文件 JSON 失败 {file_path}: {e}")
            return None
        except Exception as e:
            logger.error(f"加载会话文件失败 {file_path}: {e}")
            return None
    
    async def save_message(
        self, 
        session_id: str, 
        role: str, 
        content: str
    ):
        """
        保存消息到会话
        
        Args:
            session_id: 会话 ID
            role: 角色（user 或 assistant）
            content: 消息内容
        """
        # 加载现有会话或创建新会话
        session_data = await self.load_session(session_id)
        
        if not session_data:
            # 创建新会话
            session_data = {
                "session_id": session_id,
                "created_at": datetime.utcnow().isoformat() + "Z",
                "messages": []
            }
        
        # 添加新消息
        session_data["messages"].append({
            "role": role,
            "content": content,
            "timestamp": datetime.utcnow().isoformat() + "Z"
        })
        
        # 保存到文件
        await self._save_session_file(session_id, session_data)
    
    async def _save_session_file(self, session_id: str, session_data: Dict):
        """保存会话文件"""
        file_path = self._get_session_file_path(session_id)
        
        try:
            # 确保目录存在
            await self._ensure_sessions_dir()
            
            # 将数据序列化为 JSON
            content = json.dumps(session_data, ensure_ascii=False, indent=2)
            
            # 通过文件服务 API 创建/更新文件
            client = self._get_client()
            response = await client.post(
                f"{self.fs_base_url}/create",
                json={
                    "path": file_path,
                    "content": content,
                    "is_directory": False
                }
            )
            
            if response.status_code == 200:
                logger.debug(f"保存会话文件: {file_path}")
            else:
                logger.error(f"保存会话文件失败 {file_path}: {response.status_code} - {response.text}")
                raise Exception(f"保存失败: {response.text}")
                
        except Exception as e:
            logger.error(f"保存会话文件失败 {file_path}: {e}")
            raise
    
    async def create_session(self) -> Dict:
        """
        创建新会话
        
        Returns:
            新创建的会话数据
        """
        session_id = str(uuid.uuid4())
        session_data = {
            "session_id": session_id,
            "created_at": datetime.utcnow().isoformat() + "Z",
            "messages": []
        }
        
        await self._save_session_file(session_id, session_data)
        logger.info(f"创建新会话: {session_id}")
        
        return session_data
    
    async def clear_session(self, session_id: str):
        """
        清空会话内容（保留会话，只清空消息）
        
        Args:
            session_id: 会话 ID
        """
        session_data = await self.load_session(session_id)
        
        if not session_data:
            raise ValueError(f"会话不存在: {session_id}")
        
        # 保留会话元数据，清空消息
        session_data["messages"] = []
        
        await self._save_session_file(session_id, session_data)
        logger.info(f"清空会话: {session_id}")
    
    async def delete_session(self, session_id: str):
        """
        删除会话
        
        Args:
            session_id: 会话 ID
        """
        file_path = self._get_session_file_path(session_id)
        
        try:
            client = self._get_client()
            response = await client.delete(
                f"{self.fs_base_url}/delete",
                params={"path": file_path}
            )
            
            if response.status_code == 200:
                logger.info(f"删除会话: {session_id}")
            elif response.status_code == 404:
                logger.warning(f"会话文件不存在: {file_path}")
                # 不抛出异常，因为文件可能已经被删除
            else:
                logger.error(f"删除会话文件失败 {file_path}: {response.status_code} - {response.text}")
                raise Exception(f"删除失败: {response.text}")
                
        except Exception as e:
            logger.error(f"删除会话文件失败 {file_path}: {e}")
            raise
    
    async def close(self):
        """关闭 HTTP 客户端"""
        if self._http_client:
            await self._http_client.aclose()
            self._http_client = None


def get_ai_session_manager(container_url: str, user_id: int) -> AISessionManager:
    """
    获取 AI 会话管理器实例
    
    Args:
        container_url: 容器的基础 URL
        user_id: 用户 ID
    
    Returns:
        AI 会话管理器实例
    """
    return AISessionManager(container_url, user_id)
