"""
容器内服务应用
提供代码执行和文件管理 API
"""

from fastapi import FastAPI, HTTPException, UploadFile, File, Query
from fastapi.responses import StreamingResponse
import os
import json
import time
import shutil
from pathlib import Path
from typing import Optional, List, Dict
from contextlib import redirect_stdout, redirect_stderr
import logging
import threading

# 配置日志
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# 从环境变量获取用户 ID（用于日志）
USER_ID = os.getenv("USER_ID", "")

# 工作目录（Volume 挂载点）
WORK_DIR = Path("/home/notebook")

# 创建 FastAPI 应用
app = FastAPI(title="Notebook Container Service")

# 注意：容器内不进行认证，认证由后端负责
# 后端通过 session 管理确保每个用户调用正确的容器

# ==================== IPython Kernel 管理 ====================

# 全局 kernel 实例和锁
_kernel_instance = None
_kernel_lock = threading.Lock()
_execution_count = 0
_restarting = False  # 标记是否正在重启
_restart_lock = threading.Lock()  # 重启操作的锁


def get_kernel():
    """
    获取或创建 IPython kernel 实例（单例模式）
    
    Returns:
        TerminalInteractiveShell 实例
    """
    global _kernel_instance
    
    with _kernel_lock:
        if _kernel_instance is None:
            logger.info("创建新的 IPython kernel 实例")
            from IPython.terminal.interactiveshell import TerminalInteractiveShell
            
            # 创建新的 IPython 实例
            _kernel_instance = TerminalInteractiveShell.instance()
            logger.info("IPython kernel 已创建")
        
        return _kernel_instance


def restart_kernel():
    """
    重启 IPython kernel（重置状态而不是完全清理）
    
    注意：TerminalInteractiveShell.instance() 是单例模式，无法真正删除实例。
    因此我们使用 reset() 方法来重置命名空间和状态，而不是 cleanup()。
    
    使用 _restart_lock 确保重启操作的原子性，避免与代码执行产生竞态条件。
    
    Returns:
        bool: 是否成功
    """
    global _kernel_instance, _execution_count, _restarting
    
    # 使用独立的重启锁，确保重启操作的原子性
    with _restart_lock:
        _restarting = True  # 标记为正在重启
        try:
            with _kernel_lock:
                try:
                    if _kernel_instance is not None:
                        logger.info("重置 IPython kernel 状态")
                        try:
                            # 使用 reset() 而不是 cleanup()，避免阻塞
                            # reset() 会清除所有用户定义的变量和状态，但不会阻塞
                            _kernel_instance.reset(new_session=True)
                            logger.info("IPython kernel 状态已重置")
                        except Exception as e:
                            logger.warning(f"重置 kernel 状态时出错: {e}，尝试重新创建实例")
                            # 如果 reset() 失败，尝试清理并重新创建
                            try:
                                _kernel_instance.cleanup()
                            except Exception as cleanup_error:
                                logger.warning(f"清理 kernel 时出错: {cleanup_error}")
                            finally:
                                _kernel_instance = None
                    else:
                        logger.info("Kernel 实例不存在，创建新实例")
                    
                    # 如果实例不存在，创建新实例
                    if _kernel_instance is None:
                        logger.info("创建新的 IPython kernel 实例")
                        try:
                            from IPython.terminal.interactiveshell import TerminalInteractiveShell
                            _kernel_instance = TerminalInteractiveShell.instance()
                            logger.info("IPython kernel 已创建")
                        except Exception as e:
                            logger.error(f"创建新 kernel 实例失败: {e}", exc_info=True)
                            _kernel_instance = None
                            return False
                    
                    # 重置执行计数
                    _execution_count = 0
                    
                    logger.info("IPython kernel 已重启")
                    return True
                except Exception as e:
                    logger.error(f"重启 kernel 失败: {e}", exc_info=True)
                    _kernel_instance = None
                    return False
        finally:
            _restarting = False  # 重置标志


def cleanup_kernel():
    """
    清理 kernel（在容器关闭时调用）
    """
    global _kernel_instance
    
    with _kernel_lock:
        if _kernel_instance is not None:
            logger.info("清理 IPython kernel 实例")
            try:
                _kernel_instance.cleanup()
            except Exception as e:
                logger.warning(f"清理 kernel 时出错: {e}")
            _kernel_instance = None


# 在应用启动时创建 kernel
@app.on_event("startup")
async def startup_event():
    """应用启动时创建 kernel"""
    logger.info("容器服务启动，初始化 IPython kernel")
    get_kernel()


# 在应用关闭时清理 kernel
@app.on_event("shutdown")
async def shutdown_event():
    """应用关闭时清理 kernel"""
    logger.info("容器服务关闭，清理 IPython kernel")
    cleanup_kernel()


def get_safe_path(path: str) -> Path:
    """
    获取安全的文件路径，防止路径遍历攻击
    
    Args:
        path: 相对路径
        
    Returns:
        绝对路径（限制在 WORK_DIR 内）
    """
    if not path:
        return WORK_DIR
    
    # 移除开头的 / 和 ..，规范化路径
    clean_path = path.lstrip('/').replace('..', '')
    
    # 构建完整路径
    full_path = (WORK_DIR / clean_path).resolve()
    
    # 确保路径在 WORK_DIR 内
    try:
        full_path.relative_to(WORK_DIR.resolve())
    except ValueError:
        raise HTTPException(status_code=400, detail="路径不安全")
    
    return full_path


# ==================== 代码执行接口 ====================

@app.post("/kernel/execute")
async def execute_code(request: dict):
    """
    执行 Python 代码（使用持久 kernel）
    
    请求体:
    {
        "code": "print('Hello')\n1 + 1"
    }
    
    响应:
    {
        "output": "Hello\n2",
        "error": null,
        "execution_time": 0.123
    }
    """
    code = request.get("code", "")
    if not code:
        raise HTTPException(status_code=400, detail="代码不能为空")
    
    try:
        # 检查是否正在重启
        if _restarting:
            raise HTTPException(
                status_code=503, 
                detail="Kernel 正在重启，请稍候再试"
            )
        
        # 获取持久 kernel 实例
        ipython = get_kernel()
        
        # 再次检查（双重检查，避免在获取实例后、执行前被重启）
        if _restarting:
            raise HTTPException(
                status_code=503, 
                detail="Kernel 正在重启，请稍候再试"
            )
        
        # 记录开始时间
        start_time = time.time()
        
        # 执行代码并捕获输出
        import io
        import sys
        from contextlib import redirect_stdout, redirect_stderr
        
        # 捕获输出
        stdout_capture = io.StringIO()
        stderr_capture = io.StringIO()
        
        try:
            # 捕获 IPython 的 rich output（包括图片）
            captured_outputs = []
            
            # 自定义 display hook 来捕获图片和富文本输出
            original_display_hook = ipython.display_formatter
            
            # 重定向输出
            with redirect_stdout(stdout_capture), redirect_stderr(stderr_capture):
                # 执行代码（使用持久 kernel，保持状态）
                result = ipython.run_cell(code, store_history=True)
            
            # 获取输出
            stdout_content = stdout_capture.getvalue()
            stderr_content = stderr_capture.getvalue()
            
            # 计算执行时间
            execution_time = time.time() - start_time
            
            # 检查是否有错误
            if result.error_in_exec:
                error_msg = str(result.error_in_exec)
                if stderr_content:
                    error_msg = f"{stderr_content}\n{error_msg}"
                return {
                    "output": stdout_content,
                    "error": error_msg,
                    "execution_time": execution_time
                }
            
            # 捕获 matplotlib 等可视化库生成的图片
            try:
                import matplotlib
                import matplotlib.pyplot as plt
                from io import BytesIO
                import base64
                
                # 检查是否有 matplotlib 图形
                if hasattr(plt, 'get_fignums') and plt.get_fignums():
                    for fig_num in plt.get_fignums():
                        fig = plt.figure(fig_num)
                        if fig and (fig.axes or fig.lines):
                            # 将图形转换为 base64 PNG
                            buf = BytesIO()
                            try:
                                fig.savefig(buf, format='png', bbox_inches='tight', dpi=100, facecolor='white')
                                buf.seek(0)
                                img_bytes = buf.getvalue()
                                buf.close()
                                
                                # 编码为 base64，确保没有换行符
                                img_base64 = base64.b64encode(img_bytes).decode('utf-8')
                                
                                # 验证 base64 数据
                                if not img_base64 or len(img_base64) < 100:
                                    logger.warning(f"图片数据太短: {len(img_base64)} 字符")
                                    continue
                                
                                # 添加到输出
                                captured_outputs.append({
                                    "type": "display_data",
                                    "data": {
                                        "image/png": img_base64,
                                        "text/plain": f"<matplotlib.figure.Figure at 0x{id(fig):x}>"
                                    }
                                })
                                logger.info(f"成功捕获 matplotlib 图片，大小: {len(img_base64)} 字符")
                            except Exception as fig_error:
                                logger.error(f"保存图形失败: {fig_error}", exc_info=True)
                                buf.close()
                    
                    # 关闭所有图形以释放内存
                    plt.close('all')
            except ImportError:
                # matplotlib 未安装，忽略
                pass
            except Exception as e:
                logger.warning(f"捕获 matplotlib 图片时出错: {e}")
            
            # 构建输出列表
            outputs = []
            
            # 添加文本输出（stdout）
            if stdout_content:
                outputs.append({
                    "type": "stream",
                    "name": "stdout",
                    "text": stdout_content.rstrip()
                })
            
            # 添加图片输出
            outputs.extend(captured_outputs)
            
            # 添加执行结果（如果有）
            if result.result is not None:
                result_str = str(result.result)
                if result_str and result_str != "None":
                    outputs.append({
                        "type": "execute_result",
                        "data": {
                            "text/plain": result_str
                        }
                    })
            
            return {
                "outputs": outputs,
                "execution_time": execution_time
            }
            
        except Exception as exec_error:
            execution_time = time.time() - start_time
            error_msg = str(exec_error)
            stderr_content = stderr_capture.getvalue()
            if stderr_content:
                error_msg = f"{stderr_content}\n{error_msg}"
            
            # 返回错误格式的输出
            outputs = []
            if stdout_capture.getvalue():
                outputs.append({
                    "type": "stream",
                    "name": "stdout",
                    "text": stdout_capture.getvalue().rstrip()
                })
            outputs.append({
                "type": "error",
                "ename": type(exec_error).__name__,
                "evalue": str(exec_error),
                "traceback": [line.strip() for line in error_msg.split('\n') if line.strip()]
            })
            
            return {
                "outputs": outputs,
                "execution_time": execution_time
            }
            
    except Exception as e:
        logger.error(f"执行代码失败: {e}", exc_info=True)
        return {
            "outputs": [{
                "type": "error",
                "ename": type(e).__name__,
                "evalue": str(e),
                "traceback": []
            }],
            "execution_time": 0.0
        }


# ==================== 文件管理接口 ====================

@app.get("/fs/list")
async def list_files(
    path: str = Query(default="", description="相对路径")
):
    """
    列出指定路径下的文件和目录
    """
    try:
        # 处理空路径
        if not path:
            full_path = WORK_DIR
        else:
            full_path = get_safe_path(path)
        
        if not full_path.exists():
            raise HTTPException(status_code=404, detail="路径不存在")
        
        if not full_path.is_dir():
            raise HTTPException(status_code=400, detail="路径不是目录")
        
        files = []
        for item in full_path.iterdir():
            try:
                stat = item.stat()
                files.append({
                    "name": item.name,
                    "path": str(item.relative_to(WORK_DIR)),
                    "type": "directory" if item.is_dir() else "file",
                    "size": stat.st_size if item.is_file() else None,
                    "modified": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(stat.st_mtime))
                })
            except Exception as e:
                logger.warning(f"无法获取文件信息 {item}: {e}")
                continue
        
        # 按类型和名称排序（目录在前）
        files.sort(key=lambda x: (x["type"] != "directory", x["name"]))
        
        return {
            "files": files,
            "current_path": path
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"列出文件失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"列出文件失败: {str(e)}")


@app.get("/fs/read")
async def read_file(
    path: str = Query(description="文件路径")
):
    """
    读取文件内容
    """
    try:
        full_path = get_safe_path(path)
        
        if not full_path.exists():
            raise HTTPException(status_code=404, detail="文件不存在")
        
        if full_path.is_dir():
            raise HTTPException(status_code=400, detail="路径是目录，不是文件")
        
        # 读取文件内容
        # 检查文件扩展名，判断是否为文本文件
        file_ext = full_path.suffix.lower()
        is_text_file = file_ext in ['.txt', '.py', '.js', '.ts', '.json', '.md', '.ipynb', '.yml', '.yaml', '.xml', '.html', '.css', '.sh', '.bat', '.log', '.csv', '.tsv']
        
        if is_text_file:
            # 文本文件：使用文本模式读取，保留所有空格和换行
            try:
                with open(full_path, "r", encoding="utf-8") as f:
                    content = f.read()
                encoding = "utf-8"
            except UnicodeDecodeError:
                # 如果 UTF-8 解码失败，尝试其他编码
                try:
                    with open(full_path, "r", encoding="latin-1") as f:
                        content = f.read()
                    encoding = "latin-1"
                except Exception:
                    # 最后尝试二进制读取（但会丢失格式）
                    with open(full_path, "rb") as f:
                        content = f.read().decode("utf-8", errors="replace")
                    encoding = "binary"
        else:
            # 可能是二进制文件（如图片），使用二进制读取并 base64 编码
            try:
                with open(full_path, "rb") as f:
                    file_bytes = f.read()
                import base64
                content = base64.b64encode(file_bytes).decode('utf-8')
                encoding = "base64"
            except Exception as e:
                logger.error(f"读取二进制文件失败: {e}")
                raise HTTPException(status_code=500, detail=f"读取文件失败: {str(e)}")
        
        return {
            "path": path,
            "content": content,
            "encoding": encoding
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"读取文件失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"读取文件失败: {str(e)}")


@app.post("/fs/create")
async def create_file(request: dict):
    """
    创建文件或目录
    """
    try:
        path = request.get("path", "")
        content = request.get("content", "")
        is_directory = request.get("is_directory", False)
        
        if not path:
            raise HTTPException(status_code=400, detail="路径不能为空")
        
        full_path = get_safe_path(path)
        
        # 确保父目录存在
        full_path.parent.mkdir(parents=True, exist_ok=True)
        
        if is_directory:
            # 创建目录
            full_path.mkdir(exist_ok=True)
        else:
            # 创建文件
            with open(full_path, "w", encoding="utf-8") as f:
                f.write(content)
        
        return {
            "message": "创建成功",
            "path": path
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"创建文件失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"创建文件失败: {str(e)}")


@app.delete("/fs/delete")
async def delete_file(
    path: str = Query(description="文件或目录路径")
):
    """
    删除文件或目录
    """
    try:
        full_path = get_safe_path(path)
        
        if not full_path.exists():
            raise HTTPException(status_code=404, detail="文件或目录不存在")
        
        if full_path.is_dir():
            # 删除目录（递归）
            shutil.rmtree(full_path)
        else:
            # 删除文件
            full_path.unlink()
        
        return {
            "message": "删除成功",
            "path": path
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"删除文件失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"删除文件失败: {str(e)}")


@app.post("/fs/rename")
async def rename_file(
    old_path: str = Query(description="原文件或目录路径"),
    new_path: str = Query(description="新文件或目录路径")
):
    """
    重命名或移动文件/目录
    """
    try:
        old_full_path = get_safe_path(old_path)
        new_full_path = get_safe_path(new_path)
        
        if not old_full_path.exists():
            raise HTTPException(status_code=404, detail="原文件或目录不存在")
        
        # 检查新路径是否已存在
        if new_full_path.exists():
            raise HTTPException(status_code=400, detail="目标路径已存在")
        
        # 确保新路径的父目录存在
        new_full_path.parent.mkdir(parents=True, exist_ok=True)
        
        # 重命名/移动
        old_full_path.rename(new_full_path)
        
        return {
            "message": "重命名成功",
            "old_path": old_path,
            "new_path": new_path
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"重命名文件失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"重命名文件失败: {str(e)}")


@app.get("/fs/download")
async def download_file(
    path: str = Query(description="文件路径")
):
    """
    下载文件
    """
    try:
        full_path = get_safe_path(path)
        
        if not full_path.exists():
            raise HTTPException(status_code=404, detail="文件不存在")
        
        if full_path.is_dir():
            raise HTTPException(status_code=400, detail="路径是目录，不是文件")
        
        # 读取文件内容
        with open(full_path, "rb") as f:
            content = f.read()
        
        # 获取文件名
        filename = full_path.name
        
        return StreamingResponse(
            iter([content]),
            media_type="application/octet-stream",
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"'
            }
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"下载文件失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"下载文件失败: {str(e)}")


@app.post("/fs/upload")
async def upload_file(
    path: str = Query(description="保存路径"),
    file: UploadFile = File(...)
):
    """
    上传文件
    """
    try:
        if not path:
            raise HTTPException(status_code=400, detail="路径不能为空")
        
        full_path = get_safe_path(path)
        
        # 确保父目录存在
        full_path.parent.mkdir(parents=True, exist_ok=True)
        
        # 保存文件
        with open(full_path, "wb") as f:
            content = await file.read()
            f.write(content)
        
        file_size = len(content)
        
        return {
            "message": "上传成功",
            "path": path,
            "size": file_size
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"上传文件失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"上传文件失败: {str(e)}")


# ==================== Kernel 管理接口 ====================

@app.post("/kernel/restart")
async def restart_kernel_endpoint():
    """
    重启 IPython kernel
    
    注意：直接同步执行，即使会阻塞事件循环。
    使用 _restart_lock 确保重启操作的原子性，避免与代码执行产生竞态条件。
    
    响应:
    {
        "message": "Kernel 已重启",
        "success": true
    }
    """
    try:
        # 直接同步执行，使用 _restart_lock 确保重启操作的原子性
        success = restart_kernel()
        
        if success:
            return {
                "message": "Kernel 已重启",
                "success": True
            }
        else:
            raise HTTPException(status_code=500, detail="重启 kernel 失败")
    except Exception as e:
        logger.error(f"重启 kernel 失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"重启 kernel 失败: {str(e)}")


# ==================== 健康检查接口 ====================

@app.get("/health")
async def health_check():
    """
    健康检查
    """
    try:
        # 检查工作目录
        work_dir_exists = WORK_DIR.exists()
        
        # 检查 IPython 是否可用
        try:
            from IPython import get_ipython
            kernel_alive = True
        except:
            kernel_alive = False
        
        status = "healthy" if work_dir_exists and kernel_alive else "unhealthy"
        
        return {
            "status": status,
            "kernel_alive": kernel_alive,
            "work_dir_exists": work_dir_exists
        }
    except Exception as e:
        logger.error(f"健康检查失败: {e}")
        return {
            "status": "unhealthy",
            "kernel_alive": False,
            "error": str(e)
        }


@app.get("/")
async def root():
    """根路径"""
    return {
        "service": "Notebook Container Service",
        "version": "1.0.0",
        "user_id": USER_ID
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "app:app",
        host="0.0.0.0",
        port=8888,
        log_level="info"
    )

