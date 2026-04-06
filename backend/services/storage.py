"""
存储管理模块
支持两种挂载方式：
1) 绑定实际目录（Bind Mount）：后端可直接读写用户数据（推荐）
2) Docker Volume：兼容模式
"""

import docker
import logging
import os
from typing import Dict, Optional
from config.settings import USE_BIND_MOUNT, BIND_MOUNT_BASE, CONTAINER_MOUNT_POINT

logger = logging.getLogger(__name__)


class StorageManager:
    """存储管理器"""
    
    def __init__(self, docker_client: docker.DockerClient):
        """
        初始化存储管理器
        
        Args:
            docker_client: Docker 客户端实例
        """
        self.docker_client = docker_client
    
    @staticmethod
    def get_volume_name(user_id: int) -> str:
        """
        获取用户对应的 Volume 名称
        
        Args:
            user_id: 用户 ID
            
        Returns:
            Volume 名称
        """
        return f"user_{user_id}_vol"
    
    def ensure_volume(self, user_id: int) -> docker.models.volumes.Volume:
        """
        确保用户对应的 Volume 存在，如果不存在则创建
        
        Args:
            user_id: 用户 ID
            
        Returns:
            Volume 对象
        """
        volume_name = self.get_volume_name(user_id)
        
        try:
            # 尝试获取现有 Volume
            volume = self.docker_client.volumes.get(volume_name)
            logger.info(f"Volume {volume_name} 已存在，复用")
            return volume
        except docker.errors.NotFound:
            # Volume 不存在，创建新 Volume
            volume = self.docker_client.volumes.create(name=volume_name)
            logger.info(f"创建新 Volume: {volume_name}")
            return volume
        except Exception as e:
            logger.error(f"确保 Volume 存在失败: {e}")
            raise
    
    def get_mount_config(self, user_id: int) -> Dict[str, Dict[str, str]]:
        """
        返回 Docker SDK 兼容的挂载配置
        
        Args:
            user_id: 用户 ID
            
        Returns:
            Docker 挂载配置字典
            - Bind Mount: {host_path: {'bind': CONTAINER_MOUNT_POINT, 'mode': 'rw'}}
            - Volume: {volume_name: {'bind': CONTAINER_MOUNT_POINT, 'mode': 'rw'}}
        """
        if USE_BIND_MOUNT:
            host_path = os.path.join(BIND_MOUNT_BASE, str(user_id))
            try:
                os.makedirs(host_path, exist_ok=True)
            except Exception as e:
                logger.error(f"创建用户数据目录失败: {host_path}, {e}")
                raise
            return {
                host_path: {
                    'bind': CONTAINER_MOUNT_POINT,
                    'mode': 'rw'
                }
            }
        else:
            volume = self.ensure_volume(user_id)
            return {
                volume.name: {
                    'bind': CONTAINER_MOUNT_POINT,
                    'mode': 'rw'
                }
            }
    
    def remove_volume(self, user_id: int, force: bool = False) -> bool:
        """
        删除用户的 Volume（危险操作，仅管理员使用）
        
        Args:
            user_id: 用户 ID
            force: 是否强制删除（即使有容器在使用）
            
        Returns:
            是否成功
        """
        volume_name = self.get_volume_name(user_id)
        try:
            volume = self.docker_client.volumes.get(volume_name)
            volume.remove(force=force)
            logger.warning(f"删除 Volume: {volume_name} (用户: {user_id})")
            return True
        except docker.errors.NotFound:
            logger.warning(f"Volume {volume_name} 不存在")
            return False
        except docker.errors.APIError as e:
            if "volume is in use" in str(e).lower():
                logger.error(f"Volume {volume_name} 正在被使用，无法删除")
                if not force:
                    logger.info("提示: 使用 force=True 可强制删除")
            else:
                logger.error(f"删除 Volume 失败: {e}")
            return False
        except Exception as e:
            logger.error(f"删除 Volume 失败: {e}")
            return False
    
    def get_volume_path(self, user_id: int) -> Optional[str]:
        """
        获取 Volume 在主机上的路径（用于调试和文件列表）
        
        Args:
            user_id: 用户 ID
            
        Returns:
            Volume 路径或 None
        """
        volume_name = self.get_volume_name(user_id)
        try:
            volume = self.docker_client.volumes.get(volume_name)
            
            # 尝试从 Docker API 获取实际的挂载点
            mountpoint = volume.attrs.get("Mountpoint")
            if mountpoint and os.path.exists(mountpoint):
                return mountpoint
            
            # 回退到默认路径
            default_path = f"/var/lib/docker/volumes/{volume_name}/_data"
            if os.path.exists(default_path):
                return default_path
            
            # 在 WSL 中，路径可能在 /mnt/wsl/docker-desktop-data 下
            wsl_path = f"/mnt/wsl/docker-desktop-data/data/docker/volumes/{volume_name}/_data"
            if os.path.exists(wsl_path):
                return wsl_path
            
            # 如果都找不到，返回挂载点（即使路径不存在，Docker 可能仍在使用）
            if mountpoint:
                logger.info(f"使用 Docker 报告的挂载点: {mountpoint} (路径可能不存在，但 Volume 可用)")
                return mountpoint
            
            logger.warning(f"无法找到 Volume 路径: {volume_name}")
            return None
        except docker.errors.NotFound:
            logger.warning(f"Volume 不存在: {volume_name}")
            return None
        except Exception as e:
            logger.error(f"获取 Volume 路径失败: {e}")
            return None
    
    def list_volume_files(self, user_id: int) -> Dict:
        """
        列出 Volume 中的文件（用于调试）
        
        Args:
            user_id: 用户 ID
            
        Returns:
            包含文件列表的字典
        """
        volume_name = self.get_volume_name(user_id)
        volume_path = self.get_volume_path(user_id)
        
        if not volume_path:
            return {
                "volume_name": volume_name,
                "volume_exists": False,
                "files": []
            }
        
        files = []
        try:
            for root, dirs, filenames in os.walk(volume_path):
                # 计算相对路径
                rel_root = os.path.relpath(root, volume_path)
                if rel_root == '.':
                    rel_root = ''
                
                for filename in filenames:
                    file_path = os.path.join(root, filename)
                    rel_path = os.path.relpath(file_path, volume_path)
                    file_stat = os.stat(file_path)
                    
                    files.append({
                        "path": rel_path,
                        "size": file_stat.st_size,
                        "modified": file_stat.st_mtime
                    })
        except Exception as e:
            logger.error(f"列出文件失败: {e}")
            return {
                "volume_name": volume_name,
                "volume_exists": True,
                "error": str(e),
                "files": []
            }
        
        return {
            "volume_name": volume_name,
            "volume_path": volume_path,
            "volume_exists": True,
            "file_count": len(files),
            "files": files
        }
    
    def get_volume_info(self, user_id: int) -> Optional[Dict]:
        """
        获取 Volume 信息
        
        Args:
            user_id: 用户 ID
            
        Returns:
            Volume 信息字典或 None
        """
        volume_name = self.get_volume_name(user_id)
        try:
            volume = self.docker_client.volumes.get(volume_name)
            volume.reload()
            
            return {
                "name": volume.name,
                "driver": volume.attrs.get("Driver", "local"),
                "mountpoint": volume.attrs.get("Mountpoint", ""),
                "created_at": volume.attrs.get("CreatedAt", "")
            }
        except docker.errors.NotFound:
            return None
        except Exception as e:
            logger.error(f"获取 Volume 信息失败: {e}")
            return None
    
    def sync_to_s3(self, user_id: int, container_id: str) -> bool:
        """
        同步用户数据到 S3（模拟实现，保留接口）
        
        Args:
            user_id: 用户 ID
            container_id: 容器 ID
            
        Returns:
            是否成功
        """
        # TODO: 实现真实的 S3 同步逻辑
        # 1. 从 Volume 读取文件
        # 2. 上传到 S3/MinIO
        # 3. 记录同步状态
        logger.info(f"[模拟] 同步用户 {user_id} 的数据到 S3 (容器: {container_id})")
        logger.info(f"提示: Volume 数据已持久化，S3 同步为可选功能")
        return True
    
    def sync_from_s3(self, user_id: int, container_id: str) -> bool:
        """
        从 S3 恢复用户数据（模拟实现，保留接口）
        
        Args:
            user_id: 用户 ID
            container_id: 容器 ID
            
        Returns:
            是否成功
        """
        # TODO: 实现真实的 S3 恢复逻辑
        # 1. 从 S3/MinIO 下载文件
        # 2. 写入 Volume
        # 3. 验证数据完整性
        logger.info(f"[模拟] 从 S3 恢复用户 {user_id} 的数据 (容器: {container_id})")
        logger.info(f"提示: Volume 数据已存在，S3 恢复为可选功能")
        return True
    
    def cleanup_unused_volumes(self, days_unused: int = 90) -> int:
        """
        清理长期未使用的 Volume（可选功能）
        
        Args:
            days_unused: 未使用天数阈值
            
        Returns:
            清理的 Volume 数量
        """
        # TODO: 实现自动清理逻辑
        # 1. 检查所有 Volume
        # 2. 查找对应的会话记录
        # 3. 如果超过阈值且无活跃会话，标记删除
        logger.info(f"[TODO] 清理 {days_unused} 天未使用的 Volume")
        return 0

