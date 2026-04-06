"""
容器管理模块
使用 Docker SDK 控制容器的创建、停止和健康检查
"""

import docker
import logging
import secrets
import random
import time
from typing import Optional, Dict
from datetime import datetime
from config.settings import DOCKER_IMAGE_NAME

logger = logging.getLogger(__name__)


class ContainerManager:
    """容器管理器"""
    
    def __init__(self, docker_client: docker.DockerClient):
        """
        初始化容器管理器
        
        Args:
            docker_client: Docker 客户端实例
        """
        self.docker_client = docker_client
        self.image_name = DOCKER_IMAGE_NAME
    
    def create_container(self, user_id: int, mount_config: Dict[str, Dict[str, str]]) -> Dict[str, str]:
        """
        为用户创建新容器，自动挂载 Volume
        
        Args:
            user_id: 用户 ID
            mount_config: Volume 挂载配置（由 StorageManager.get_mount_config 提供）
            
        Returns:
            包含 container_id 和 container_url 的字典
        """
        try:
            # 生成随机认证 token
            auth_token = secrets.token_urlsafe(32)
            
            # 随机端口映射（避免冲突）
            host_port = random.randint(10000, 65535)
            
            # 容器名称
            container_name = f"notebook_user_{user_id}_{int(datetime.now().timestamp())}"
            
            # 创建容器（使用传入的 mount_config）
            container = self.docker_client.containers.create(
                image=self.image_name,
                name=container_name,
                volumes=mount_config,  # 使用 StorageManager 提供的挂载配置
                ports={
                    "8888/tcp": host_port  # Jupyter Notebook 默认端口 8888
                },
                environment={
                    "AUTH_TOKEN": auth_token,
                    "USER_ID": str(user_id),
                    "JUPYTER_ENABLE_LAB": "yes"
                },
                detach=True,
                restart_policy={"Name": "unless-stopped"},
                tty=True,
                stdin_open=True
            )
            
            # 启动容器
            logger.info(f"正在启动容器: {container.id[:12]} (用户: {user_id}, 端口: {host_port})")
            container.start()
            
            # 构建容器内部访问 URL
            # 注意：这里使用 localhost，实际部署时应该使用容器 IP 或服务发现
            container_url = f"http://localhost:{host_port}"
            
            # 等待容器完全就绪
            logger.info(f"等待容器就绪: {container.id[:12]}")
            is_ready = self.wait_for_container_ready(container_url, max_retries=30, retry_interval=1)
            
            if not is_ready:
                logger.error(f"容器 {container.id[:12]} 在超时时间内未能就绪")
                raise Exception(f"容器启动超时，未能就绪")
            
            logger.info(f"容器已就绪: {container.id[:12]} (用户: {user_id}, 端口: {host_port}, URL: {container_url})")
            
            return {
                "container_id": container.id,
                "container_url": container_url,
                "auth_token": auth_token,
                "host_port": str(host_port)
            }
            
        except docker.errors.ImageNotFound:
            logger.error(f"镜像 {self.image_name} 不存在，请先构建镜像")
            raise Exception(f"镜像 {self.image_name} 不存在")
        except Exception as e:
            logger.error(f"创建容器失败: {e}")
            raise
    
    def stop_container(self, container_id: str) -> bool:
        """
        停止容器
        
        Args:
            container_id: 容器 ID
            
        Returns:
            是否成功
        """
        try:
            container = self.docker_client.containers.get(container_id)
            container.stop(timeout=10)
            logger.info(f"停止容器: {container_id[:12]}")
            return True
        except docker.errors.NotFound:
            logger.warning(f"容器 {container_id[:12]} 不存在")
            return False
        except Exception as e:
            logger.error(f"停止容器失败: {e}")
            return False
    
    def remove_container(self, container_id: str) -> bool:
        """
        删除容器
        
        Args:
            container_id: 容器 ID
            
        Returns:
            是否成功
        """
        try:
            container = self.docker_client.containers.get(container_id)
            container.remove(force=True)
            logger.info(f"删除容器: {container_id[:12]}")
            return True
        except docker.errors.NotFound:
            logger.warning(f"容器 {container_id[:12]} 不存在")
            return False
        except Exception as e:
            logger.error(f"删除容器失败: {e}")
            return False
    
    def check_health(self, container_id: str) -> bool:
        """
        检查容器健康状态
        
        Args:
            container_id: 容器 ID
            
        Returns:
            容器是否健康运行
        """
        try:
            container = self.docker_client.containers.get(container_id)
            container.reload()
            
            # 检查容器状态
            if container.status != "running":
                return False
            
            # TODO: 可以添加更详细的健康检查
            # 例如：调用容器内的 /health 端点
            
            return True
        except docker.errors.NotFound:
            return False
        except Exception as e:
            logger.error(f"检查容器健康状态失败: {e}")
            return False
    
    def wait_for_container_ready(self, container_url: str, max_retries: int = 30, retry_interval: float = 1.0) -> bool:
        """
        等待容器完全就绪（通过健康检查端点）
        
        Args:
            container_url: 容器 URL
            max_retries: 最大重试次数
            retry_interval: 重试间隔（秒）
            
        Returns:
            容器是否就绪
        """
        import httpx
        
        health_url = f"{container_url}/health"
        
        for attempt in range(max_retries):
            try:
                with httpx.Client(timeout=2.0) as client:
                    response = client.get(health_url)
                    if response.status_code == 200:
                        result = response.json()
                        if result.get("status") == "healthy":
                            logger.info(f"容器就绪检查成功 (尝试 {attempt + 1}/{max_retries})")
                            return True
            except Exception as e:
                if attempt < max_retries - 1:
                    logger.debug(f"容器就绪检查失败 (尝试 {attempt + 1}/{max_retries}): {e}")
                else:
                    logger.warning(f"容器就绪检查最终失败: {e}")
            
            if attempt < max_retries - 1:
                time.sleep(retry_interval)
        
        return False
    
    def get_container_info(self, container_id: str) -> Optional[Dict]:
        """
        获取容器信息
        
        Args:
            container_id: 容器 ID
            
        Returns:
            容器信息字典
        """
        try:
            container = self.docker_client.containers.get(container_id)
            container.reload()
            
            return {
                "id": container.id,
                "name": container.name,
                "status": container.status,
                "image": container.image.tags[0] if container.image.tags else "unknown"
            }
        except docker.errors.NotFound:
            return None
        except Exception as e:
            logger.error(f"获取容器信息失败: {e}")
            return None

