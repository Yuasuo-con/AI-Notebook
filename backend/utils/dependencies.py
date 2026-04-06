"""
依赖注入工具
"""

from typing import Optional
from services.storage import StorageManager
from services.container import ContainerManager
import logging

logger = logging.getLogger(__name__)

# 全局管理器实例（在 main.py 中初始化）
_storage_manager: Optional[StorageManager] = None
_container_manager: Optional[ContainerManager] = None


def set_storage_manager(manager: StorageManager):
    """设置全局 storage_manager 实例"""
    global _storage_manager
    _storage_manager = manager


def get_storage_manager() -> Optional[StorageManager]:
    """获取全局 storage_manager 实例"""
    return _storage_manager


def set_container_manager(manager: ContainerManager):
    """设置全局 container_manager 实例"""
    global _container_manager
    _container_manager = manager


def get_container_manager() -> Optional[ContainerManager]:
    """获取全局 container_manager 实例"""
    return _container_manager

