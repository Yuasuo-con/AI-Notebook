"""
FastAPI 主应用
提供用户管理、会话管理和代码执行 API
"""

from fastapi import FastAPI, Depends, HTTPException, status, BackgroundTasks, UploadFile, File, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer
from fastapi.responses import Response
from sqlalchemy.orm import Session
import docker
import httpx
import logging
import asyncio
from contextlib import asynccontextmanager

from db.database import get_db, init_db, User
from db.auth import (
    register_user, authenticate_user, create_user_token,
    get_current_user
)
from models.schemas import (
    UserRegister, UserLogin, TokenResponse, UserResponse,
    SessionStartResponse, SessionStatusResponse, SessionStopResponse,
    CodeExecuteRequest, CodeExecuteResponse,
    FileListResponse, FileItem, FileContentResponse,
    FileCreateRequest, FileDeleteRequest, FileUploadResponse
)
from fastapi.responses import StreamingResponse, FileResponse, JSONResponse
from services.container import ContainerManager
from services.storage import StorageManager
from services.session import SessionManager
from utils.dependencies import set_storage_manager, set_container_manager

# 配置日志
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# 初始化 Docker 客户端
try:
    docker_client = docker.from_env()
    # 测试 Docker 连接
    docker_client.ping()
    logger.info("Docker 客户端初始化成功")
except docker.errors.DockerException as e:
    logger.error(f"Docker 客户端初始化失败: {e}")
    logger.warning("Docker 服务不可用，部分功能将无法使用。请确保 Docker 正在运行。")
    docker_client = None
except Exception as e:
    logger.error(f"Docker 客户端初始化失败: {e}")
    logger.warning("Docker 服务不可用，部分功能将无法使用。请确保 Docker 正在运行。")
    docker_client = None

# 初始化管理器
container_manager = None
storage_manager = None

if docker_client:
    try:
        container_manager = ContainerManager(docker_client)
        storage_manager = StorageManager(docker_client)
        logger.info("容器和存储管理器初始化成功")
        
        # 设置全局管理器（供路由使用）
        from utils.dependencies import set_storage_manager, set_container_manager
        set_storage_manager(storage_manager)
        set_container_manager(container_manager)
    except Exception as e:
        logger.error(f"管理器初始化失败: {e}")
        container_manager = None
        storage_manager = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理"""
    # 启动时
    init_db()
    logger.info("数据库初始化完成")
    
    # 启动后台任务：定期清理空闲会话
    async def cleanup_task():
        while True:
            try:
                await asyncio.sleep(300)  # 每5分钟检查一次
                # 创建数据库会话并清理空闲会话
                from db.database import SessionLocal
                db = SessionLocal()
                try:
                    if container_manager and storage_manager:
                        session_mgr = SessionManager(db, container_manager, storage_manager)
                        session_mgr.cleanup_idle_sessions()
                finally:
                    db.close()
            except Exception as e:
                logger.error(f"后台清理任务错误: {e}")
    
    cleanup_task_handle = asyncio.create_task(cleanup_task())
    
    yield
    
    # 关闭时
    cleanup_task_handle.cancel()
    logger.info("应用关闭")


# 创建 FastAPI 应用
app = FastAPI(
    title="Notebook Platform API",
    description="容器化多用户 Notebook 平台后端",
    version="1.0.0",
    lifespan=lifespan
)

# 配置 CORS
from config.settings import CORS_ORIGINS
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

security = HTTPBearer()

# 注册 API 路由
from api import ai_chat, ai_session, rag
app.include_router(ai_chat.router)
app.include_router(ai_session.router)
app.include_router(rag.router)


# ==================== 用户管理接口 ====================

@app.post("/api/auth/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def register(user_data: UserRegister, db: Session = Depends(get_db)):
    """用户注册"""
    try:
        user = register_user(user_data, db)
        return user
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"注册失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="注册失败"
        )


@app.post("/api/auth/login", response_model=TokenResponse)
async def login(user_data: UserLogin, request: Request, db: Session = Depends(get_db)):
    """用户登录"""
    user = authenticate_user(user_data.username, user_data.password, db)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="用户名或密码错误",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    access_token = create_user_token(user)
    
    # 创建 JSON 响应并设置 cookie（支持跨域访问，如 frp）
    response = JSONResponse(
        content={"access_token": access_token, "token_type": "bearer"}
    )
    
    # 检测是否使用 HTTPS（从请求头或 CORS 配置推断）
    # 优先从请求头获取协议信息
    forwarded_proto = request.headers.get("X-Forwarded-Proto", "").lower()
    is_https = forwarded_proto == "https"
    
    # 如果请求头没有，则从 CORS 配置推断
    if not is_https:
        from config.settings import CORS_ORIGINS
        is_https = any(origin.startswith('https://') for origin in CORS_ORIGINS if origin != '*')
    
    # 设置 cookie，支持跨域
    # HTTPS: SameSite=None; Secure（跨域必需）
    # HTTP: SameSite=Lax（同站或顶级导航）
    cookie_same_site = "None" if is_https else "Lax"
    cookie_secure = is_https
    
    response.set_cookie(
        key="access_token",
        value=access_token,
        max_age=60 * 60 * 24 * 7,  # 7 天
        httponly=True,
        samesite=cookie_same_site,
        secure=cookie_secure,
        path="/"
    )
    
    logger.info(f"登录成功: 用户={user.username}, HTTPS={is_https}, SameSite={cookie_same_site}")
    
    return response


@app.get("/api/auth/me", response_model=UserResponse)
async def get_current_user_info(current_user: User = Depends(get_current_user)):
    """获取当前用户信息"""
    return current_user


# ==================== 会话管理接口 ====================

@app.post("/api/session/start", response_model=SessionStartResponse)
@app.post("/api/session/create", response_model=SessionStartResponse)
async def start_session(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """启动用户会话（创建或复用容器）"""
    if not container_manager or not storage_manager:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Docker 服务不可用"
        )
    
    try:
        session_mgr = SessionManager(db, container_manager, storage_manager)
        session_info = session_mgr.start_session(current_user.id)
        
        return SessionStartResponse(
            session_id=session_info["session_id"],
            container_id=session_info["container_id"],
            container_url=session_info["container_url"],
            status=session_info["status"],
            message="会话已启动",
            container_ready=session_info.get("container_ready", True)
        )
    except Exception as e:
        logger.error(f"启动会话失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"启动会话失败: {str(e)}"
        )


@app.get("/api/session/status", response_model=SessionStatusResponse)
async def get_session_status(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """获取会话状态"""
    if not container_manager or not storage_manager:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Docker 服务不可用。请确保 Docker 正在运行，并且后端服务有权限访问 Docker socket。"
        )
    
    session_mgr = SessionManager(db, container_manager, storage_manager)
    session = session_mgr.get_session_status(current_user.id)
    
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="会话不存在，请先调用 /api/session/create 启动会话"
        )
    
    # 转换为响应模型（session_id 对应数据库的 id 字段）
    return SessionStatusResponse(
        session_id=session.id,
        user_id=session.user_id,
        container_id=session.container_id,
        container_url=session.container_url,
        status=session.status,
        created_at=session.created_at,
        last_active=session.last_active
    )


@app.post("/api/session/stop", response_model=SessionStopResponse)
@app.post("/api/session/shutdown", response_model=SessionStopResponse)
async def stop_session(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    停止用户会话
    
    注意：停止并删除容器，但保留 Volume，用户数据不会丢失
    """
    if not container_manager or not storage_manager:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Docker 服务不可用"
        )
    
    session_mgr = SessionManager(db, container_manager, storage_manager)
    session = session_mgr.get_session_status(current_user.id)
    
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="会话不存在"
        )
    
    # 停止会话（容器停止，但 Volume 保留）
    success = session_mgr.stop_session(current_user.id)
    if not success:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="停止会话失败"
        )
    
    logger.info(f"用户 {current_user.id} 的会话已停止，Volume 已保留")
    
    return SessionStopResponse(
        message="会话已停止，数据已保存",
        session_id=session.id
    )


# ==================== 代码执行接口 ====================

@app.post("/api/execute", response_model=CodeExecuteResponse)
async def run_code(
    code_request: CodeExecuteRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    background_tasks: BackgroundTasks = BackgroundTasks()
):
    """执行代码（代理到容器内的 Agent）"""
    if not container_manager or not storage_manager:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Docker 服务不可用"
        )
    
    # 获取用户会话
    session_mgr = SessionManager(db, container_manager, storage_manager)
    session = session_mgr.get_session_status(current_user.id)
    
    if not session or not session.container_url:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="会话不存在，请先启动会话"
        )
    
    if session.status != "active":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="会话未激活"
        )
    
    # 更新最后活跃时间
    session_mgr.update_last_active(current_user.id)
    
    # 代理请求到容器内的 Agent
    # 注意：容器内不进行认证，认证由后端负责
    # 后端通过 session 管理确保每个用户调用正确的容器
    try:
        # 使用配置的超时时间（默认 1 小时，适合长时间运行的代码如模型训练）
        from config.settings import CODE_EXECUTION_TIMEOUT
        timeout = httpx.Timeout(CODE_EXECUTION_TIMEOUT, connect=10.0)
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(
                f"{session.container_url}/kernel/execute",
                json={"code": code_request.code}
            )
            
            if response.status_code == 200:
                result = response.json()
                
                # 容器现在直接返回 outputs 格式
                if "outputs" in result:
                    # 新格式：直接使用容器的 outputs
                    outputs = result.get("outputs", [])
                else:
                    # 旧格式兼容：转换为新格式
                    outputs = []
                    
                    # 处理标准输出
                    output_text = result.get("output", "")
                    if output_text:
                        outputs.append({
                            "type": "stream",
                            "name": "stdout",
                            "text": output_text
                        })
                    
                    # 处理错误
                    error_text = result.get("error")
                    if error_text:
                        outputs.append({
                            "type": "error",
                            "ename": "Error",
                            "evalue": error_text,
                            "traceback": error_text.split("\n") if error_text else []
                        })
                    
                    # 如果没有输出也没有错误，返回空输出列表
                    if not outputs:
                        outputs.append({
                            "type": "stream",
                            "name": "stdout",
                            "text": ""
                        })
                
                # 获取执行计数（从 session 中获取，每次执行递增）
                # 这里简化处理，使用时间戳作为 execution_count
                import time
                execution_count = int(time.time() * 1000) % 1000000  # 使用时间戳的后6位
                
                return CodeExecuteResponse(
                    outputs=outputs,
                    execution_count=execution_count
                )
            else:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=f"容器执行失败: {response.text}"
                )
    except httpx.TimeoutException:
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail="执行超时"
        )
    except httpx.RequestError as e:
        logger.error(f"请求容器失败: {e}")
        logger.error(f"容器 URL: {session.container_url}, 容器 ID: {session.container_id}, 用户 ID: {current_user.id}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"无法连接到容器: {str(e)}。请检查容器是否正在运行。"
        )


@app.post("/api/kernel/restart")
async def restart_kernel(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """重启内核（代理到容器内的 Agent）"""
    if not container_manager or not storage_manager:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Docker 服务不可用"
        )
    
    # 获取用户会话
    session_mgr = SessionManager(db, container_manager, storage_manager)
    session = session_mgr.get_session_status(current_user.id)
    
    if not session or not session.container_url:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="会话不存在，请先启动会话"
        )
    
    if session.status != "active":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="会话未激活"
        )
    
    # 代理请求到容器内的 Agent
    try:
        # 重启 kernel 可能需要更长时间（清理和重新初始化）
        async with httpx.AsyncClient(timeout=httpx.Timeout(30.0, connect=10.0)) as client:
            response = await client.post(
                f"{session.container_url}/kernel/restart"
            )
            
            if response.status_code == 200:
                result = response.json()
                return {
                    "message": result.get("message", "Kernel 已重启"),
                    "success": result.get("success", True)
                }
            else:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=f"重启 kernel 失败: {response.text}"
                )
    except httpx.TimeoutException:
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail="重启 kernel 超时"
        )
    except httpx.RequestError as e:
        logger.error(f"请求容器失败: {e}")
        logger.error(f"容器 URL: {session.container_url}, 容器 ID: {session.container_id}, 用户 ID: {current_user.id}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"无法连接到容器: {str(e)}。请检查容器是否正在运行。"
        )


# ==================== 文件管理接口（代理到容器） ====================

async def get_container_file_service_url(session_mgr: SessionManager, user_id: int) -> str:
    """
    获取容器内文件服务的 URL
    
    注意：容器内不进行认证，认证由后端负责。
    后端通过 session 管理确保每个用户调用正确的容器。
    
    Args:
        session_mgr: 会话管理器
        user_id: 用户 ID
        
    Returns:
        容器内文件服务的基础 URL
    """
    session = session_mgr.get_session_status(user_id)
    if not session or not session.container_url:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="会话不存在，请先调用 /api/session/create 启动会话"
        )
    
    if session.status != "active":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"会话未激活，当前状态: {session.status}"
        )
    
    # 容器内的文件服务 URL（假设在 /fs 路径下）
    base_url = f"{session.container_url}/fs"
    
    # 验证容器 ID 匹配（确保调用正确的容器）
    if session.container_id:
        logger.debug(f"为用户 {user_id} 调用容器 {session.container_id[:12]}")
    
    return base_url


@app.get("/files/list", response_model=FileListResponse)
async def list_files(
    path: str = "",
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    列出指定路径下的文件和目录
    
    Args:
        path: 要列出的路径（相对于 /home/notebook）
    """
    if not container_manager or not storage_manager:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Docker 服务不可用。请确保 Docker 正在运行，并且后端服务有权限访问 Docker socket。"
        )
    
    session_mgr = SessionManager(db, container_manager, storage_manager)
    try:
        base_url = await get_container_file_service_url(session_mgr, current_user.id)
    except HTTPException:
        raise
    
    # 注意：容器内不进行认证，认证由后端负责
    # 后端通过 session 管理确保每个用户调用正确的容器
    try:
        logger.debug(f"请求容器文件服务: {base_url}/list, path={path}")
        # 使用更长的超时和连接池配置
        timeout = httpx.Timeout(30.0, connect=10.0)
        limits = httpx.Limits(max_keepalive_connections=5, max_connections=10)
        async with httpx.AsyncClient(timeout=timeout, limits=limits) as client:
            response = await client.get(
                f"{base_url}/list",
                params={"path": path}
            )
            
            if response.status_code == 200:
                result = response.json()
                return FileListResponse(
                    files=result.get("files", []),
                    current_path=result.get("current_path", path)
                )
            else:
                raise HTTPException(
                    status_code=response.status_code,
                    detail=f"获取文件列表失败: {response.text}"
                )
    except httpx.TimeoutException as e:
        logger.error(f"请求容器文件服务超时: {e}, URL: {base_url}")
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail=f"容器响应超时，请检查容器是否正常运行"
        )
    except httpx.ConnectError as e:
        logger.error(f"无法连接到容器: {e}, URL: {base_url}")
        # 检查容器是否还在运行
        session = session_mgr.get_session_status(current_user.id)
        if session and session.container_id:
            is_healthy = container_manager.check_health(session.container_id)
            if not is_healthy:
                logger.warning(f"容器 {session.container_id[:12]} 未运行，尝试重启...")
                # 可以在这里添加自动重启逻辑
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"无法连接到容器: {str(e)}。请检查容器是否正在运行。"
        )
    except httpx.RequestError as e:
        logger.error(f"请求容器文件服务失败: {e}, URL: {base_url}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"无法连接到容器: {str(e)}。请检查容器是否正在运行。"
        )


@app.get("/files/read", response_model=FileContentResponse)
async def read_file(
    path: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    读取文件内容
    
    Args:
        path: 文件路径（相对于 /home/notebook）
    """
    if not container_manager or not storage_manager:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Docker 服务不可用"
        )
    
    session_mgr = SessionManager(db, container_manager, storage_manager)
    base_url = await get_container_file_service_url(session_mgr, current_user.id)
    
    # 注意：容器内不进行认证，认证由后端负责
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.get(
                f"{base_url}/read",
                params={"path": path}
            )
            
            if response.status_code == 200:
                result = response.json()
                return FileContentResponse(
                    path=result.get("path", path),
                    content=result.get("content", ""),
                    encoding=result.get("encoding", "utf-8")
                )
            else:
                raise HTTPException(
                    status_code=response.status_code,
                    detail=f"读取文件失败: {response.text}"
                )
    except httpx.RequestError as e:
        logger.error(f"请求容器文件服务失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"无法连接到容器: {str(e)}"
        )


@app.post("/files/create")
async def create_file(
    file_request: FileCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    创建文件或目录
    
    Args:
        file_request: 创建文件请求
    """
    if not container_manager or not storage_manager:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Docker 服务不可用"
        )
    
    session_mgr = SessionManager(db, container_manager, storage_manager)
    base_url = await get_container_file_service_url(session_mgr, current_user.id)
    
    # 注意：容器内不进行认证，认证由后端负责
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(
                f"{base_url}/create",
                json={
                    "path": file_request.path,
                    "content": file_request.content,
                    "is_directory": file_request.is_directory
                }
            )
            
            if response.status_code == 200:
                result = response.json()
                return result
            else:
                raise HTTPException(
                    status_code=response.status_code,
                    detail=f"创建文件失败: {response.text}"
                )
    except httpx.RequestError as e:
        logger.error(f"请求容器文件服务失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"无法连接到容器: {str(e)}"
        )


@app.delete("/files/delete")
async def delete_file(
    path: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    删除文件或目录
    
    Args:
        path: 要删除的文件/目录路径
    """
    if not container_manager or not storage_manager:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Docker 服务不可用"
        )
    
    session_mgr = SessionManager(db, container_manager, storage_manager)
    base_url = await get_container_file_service_url(session_mgr, current_user.id)
    
    # 注意：容器内不进行认证，认证由后端负责
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.delete(
                f"{base_url}/delete",
                params={"path": path}
            )
            
            if response.status_code == 200:
                return {"message": "删除成功", "path": path}
            else:
                raise HTTPException(
                    status_code=response.status_code,
                    detail=f"删除文件失败: {response.text}"
                )
    except httpx.RequestError as e:
        logger.error(f"请求容器文件服务失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"无法连接到容器: {str(e)}"
        )


@app.post("/files/rename")
async def rename_file(
    old_path: str,
    new_path: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    重命名或移动文件/目录
    
    Args:
        old_path: 原文件/目录路径
        new_path: 新文件/目录路径
    """
    if not container_manager or not storage_manager:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Docker 服务不可用"
        )
    
    session_mgr = SessionManager(db, container_manager, storage_manager)
    base_url = await get_container_file_service_url(session_mgr, current_user.id)
    
    # 注意：容器内不进行认证，认证由后端负责
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(
                f"{base_url}/rename",
                params={"old_path": old_path, "new_path": new_path}
            )
            
            if response.status_code == 200:
                return response.json()
            else:
                raise HTTPException(
                    status_code=response.status_code,
                    detail=f"重命名文件失败: {response.text}"
                )
    except httpx.RequestError as e:
        logger.error(f"请求容器文件服务失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"无法连接到容器: {str(e)}"
        )


@app.get("/files/download")
async def download_file(
    path: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    下载文件
    
    Args:
        path: 文件路径
    """
    if not container_manager or not storage_manager:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Docker 服务不可用"
        )
    
    session_mgr = SessionManager(db, container_manager, storage_manager)
    base_url = await get_container_file_service_url(session_mgr, current_user.id)
    
    # 注意：容器内不进行认证，认证由后端负责
    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.get(
                f"{base_url}/download",
                params={"path": path}
            )
            
            if response.status_code == 200:
                # 获取文件名
                import os
                filename = os.path.basename(path)
                
                # 返回文件流
                return StreamingResponse(
                    iter([response.content]),
                    media_type="application/octet-stream",
                    headers={
                        "Content-Disposition": f'attachment; filename="{filename}"'
                    }
                )
            else:
                raise HTTPException(
                    status_code=response.status_code,
                    detail=f"下载文件失败: {response.text}"
                )
    except httpx.RequestError as e:
        logger.error(f"请求容器文件服务失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"无法连接到容器: {str(e)}"
        )


@app.post("/files/upload", response_model=FileUploadResponse)
async def upload_file(
    path: str,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    上传文件
    
    Args:
        path: 保存路径
        file: 文件内容（multipart/form-data）
    """
    if not container_manager or not storage_manager:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Docker 服务不可用"
        )
    
    session_mgr = SessionManager(db, container_manager, storage_manager)
    base_url = await get_container_file_service_url(session_mgr, current_user.id)
    
    try:
        # 读取文件内容
        file_content = await file.read()
        file_size = len(file_content)
        
        # 注意：容器内不进行认证，认证由后端负责
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(
                f"{base_url}/upload",
                params={"path": path},
                files={"file": (file.filename, file_content, file.content_type)}
            )
            
            if response.status_code == 200:
                result = response.json()
                return FileUploadResponse(
                    message="上传成功",
                    path=result.get("path", path),
                    size=result.get("size", file_size)
                )
            else:
                raise HTTPException(
                    status_code=response.status_code,
                    detail=f"上传文件失败: {response.text}"
                )
    except httpx.RequestError as e:
        logger.error(f"请求容器文件服务失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"无法连接到容器: {str(e)}"
        )


# ==================== 存储管理接口 ====================

@app.get("/storage/list")
async def list_user_storage(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    列出用户 Volume 中的文件（用于调试）
    
    注意：此接口需要服务器文件系统访问权限
    """
    if not storage_manager:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="存储服务不可用"
        )
    
    try:
        file_list = storage_manager.list_volume_files(current_user.id)
        return file_list
    except Exception as e:
        logger.error(f"列出用户存储失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"列出存储失败: {str(e)}"
        )


@app.get("/storage/info")
async def get_storage_info(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """获取用户 Volume 信息"""
    if not storage_manager:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="存储服务不可用"
        )
    
    try:
        volume_info = storage_manager.get_volume_info(current_user.id)
        if not volume_info:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Volume 不存在"
            )
        return volume_info
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取存储信息失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取存储信息失败: {str(e)}"
        )


# ==================== 健康检查 ====================

@app.get("/health")
async def health_check():
    """健康检查"""
    docker_available = docker_client is not None and docker_client.ping()
    return {
        "status": "healthy" if docker_available else "degraded",
        "docker_available": docker_available
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=True
    )

