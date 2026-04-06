"""
AI 聊天路由
"""

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional
import logging
import json
import asyncio

from db.database import get_db, User
from db.auth import get_current_user
from agent.client import get_ai_client
from agent.session_manager import get_ai_session_manager
from services.container import ContainerManager
from services.storage import StorageManager
from services.session import SessionManager
from services.rag.rag_manager import RAGManager
from config.settings import BIND_MOUNT_BASE

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/ai", tags=["AI"])

_rag_manager: Optional[RAGManager] = None

def get_rag_manager() -> RAGManager:
    global _rag_manager
    if _rag_manager is None:
        global_kb = f"{BIND_MOUNT_BASE}/global_kb"
        user_base = BIND_MOUNT_BASE
        _rag_manager = RAGManager(global_kb_path=global_kb, user_base_path=user_base)
    return _rag_manager

def build_rag_context(user_id: int, query: str, notebook_id: Optional[str] = None, k: int = 4, max_chars: int = 2000) -> str:
    try:
        rag = get_rag_manager()
        docs = rag.search(user_id=user_id, query=query, notebook_id=notebook_id, k=k)
        
        # 记录检索到的文档信息
        logger.info(f"[RAG调试] 检索到 {len(docs)} 个文档")
        for i, doc in enumerate(docs):
            content_preview = (doc.page_content or "")[:100].replace('\n', ' ')
            source = doc.metadata.get('source', '未知来源')
            logger.info(f"[RAG调试] 文档 {i+1}: 来源={source}, 内容预览='{content_preview}...'")
        
        parts = []
        size = 0
        for d in docs:
            text = (d.page_content or "").strip()
            if not text:
                continue
            if size + len(text) > max_chars:
                remaining = max_chars - size
                if remaining > 0:
                    parts.append(text[:remaining])
                    size += remaining
                break
            parts.append(text)
            size += len(text)
        if not parts:
            logger.info("[RAG调试] 没有有效的文档内容，返回空上下文")
            return ""
        
        context = "相关知识（RAG）：\n" + "\n\n".join(parts)
        logger.info(f"[RAG调试] 构建的RAG上下文长度: {len(context)} 字符")
        return context
    except Exception as e:
        logger.warning(f"RAG 检索失败，忽略RAG上下文: {e}", exc_info=True)
        return ""

class ChatRequest(BaseModel):
    """聊天请求"""
    session_id: str
    message: str
    context: Optional[str] = None  # 可选的上下文代码
    use_rag: bool = True  # 是否使用RAG检索，默认为True（优化和解释代码时设为False）


class ChatResponse(BaseModel):
    """聊天响应"""
    status: str
    answer: Optional[str] = None
    message: str = ""


@router.post("/chat", response_model=ChatResponse)
async def chat(
    request: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    AI 聊天接口
    
    1. 从用户卷中加载该会话上下文
    2. 追加用户消息
    3. 调用 AI
    4. 保存 AI 回复
    5. 返回结果
    """
    try:
        # 获取容器 URL
        from utils.dependencies import get_container_manager, get_storage_manager
        container_manager = get_container_manager()
        storage_manager = get_storage_manager()
        
        if not container_manager or not storage_manager:
            return ChatResponse(
                status="error",
                message="Docker 服务不可用"
            )
        
        session_mgr = SessionManager(db, container_manager, storage_manager)
        session = session_mgr.get_session_status(current_user.id)
        
        if not session or not session.container_url:
            return ChatResponse(
                status="error",
                message="会话不存在，请先启动会话"
            )
        
        # 获取 AI 会话管理器（通过容器文件服务 API）
        ai_session_manager = get_ai_session_manager(session.container_url, current_user.id)
        
        # 加载会话上下文
        session_data = await ai_session_manager.load_session(request.session_id)
        
        if not session_data:
            return ChatResponse(
                status="error",
                message=f"会话不存在: {request.session_id}"
            )
        
        # 构建消息历史
        messages = []
        for msg in session_data.get("messages", []):
            messages.append({
                "role": msg.get("role"),
                "content": msg.get("content")
            })
        
        # 构造显示消息（不包含RAG，仅用户问题+可选代码）
        display_message = request.message
        if request.context:
            display_message = f"上下文代码：\n```python\n{request.context}\n```\n\n问题：{request.message}"
        
        # 构造用于LLM的消息（根据use_rag参数决定是否包含RAG上下文）
        base_query = request.message
        if request.context:
            base_query = f"{base_query}\n\n代码：\n{request.context}"
        
        rag_ctx = ""
        if request.use_rag:
            rag_ctx = build_rag_context(current_user.id, base_query, notebook_id=None, k=4, max_chars=2000)
            
            # 打印RAG上下文（用于调试）
            logger.info(f"[RAG调试] 用户查询: {base_query[:200]}...")
            logger.info(f"[RAG调试] RAG上下文长度: {len(rag_ctx)} 字符")
            if rag_ctx:
                logger.info(f"[RAG调试] RAG上下文前500字符: {rag_ctx[:500]}...")
            else:
                logger.info("[RAG调试] 未检索到RAG上下文")
        else:
            logger.info(f"[RAG调试] use_rag=False，跳过RAG检索，查询: {base_query[:200]}...")
        
        llm_message = display_message if display_message else request.message
        if rag_ctx:
            llm_message = f"{rag_ctx}\n\n{llm_message}"
        
        # 仅保存显示消息到会话
        messages.append({
            "role": "user",
            "content": display_message
        })
        
        # 保存用户消息
        await ai_session_manager.save_message(
            request.session_id,
            "user",
            display_message
        )
        
        # 调用 AI
        ai_client = get_ai_client()
        try:
            # 使用包含RAG的消息调用LLM，不改变已保存的显示内容
            llm_messages = list(messages[:-1]) + [{"role": "user", "content": llm_message}]
            logger.info(f"[RAG调试] 准备调用AI，消息总数: {len(llm_messages)}, 最后一条消息长度: {len(llm_message)} 字符")
            ai_answer = await ai_client.call_ai(llm_messages)
        except ValueError as e:
            return ChatResponse(
                status="error",
                message=str(e)
            )
        except Exception as e:
            logger.error(f"AI 调用失败: {e}")
            return ChatResponse(
                status="error",
                message=f"AI 调用失败: {str(e)}"
            )
        
        # 保存 AI 回复
        await ai_session_manager.save_message(
            request.session_id,
            "assistant",
            ai_answer
        )
        
        return ChatResponse(
            status="ok",
            answer=ai_answer,
            message=""
        )
        
    except Exception as e:
        logger.error(f"聊天处理失败: {e}")
        return ChatResponse(
            status="error",
            message=f"处理失败: {str(e)}"
        )


@router.post("/chat/stream")
async def chat_stream(
    request: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    AI 聊天流式接口
    
    返回 Server-Sent Events (SSE) 格式的流式响应
    """
    async def generate():
        try:
            # 获取容器 URL
            from utils.dependencies import get_container_manager, get_storage_manager
            container_manager = get_container_manager()
            storage_manager = get_storage_manager()
            
            if not container_manager or not storage_manager:
                yield f"data: {json.dumps({'status': 'error', 'message': 'Docker 服务不可用'})}\n\n"
                return
            
            session_mgr = SessionManager(db, container_manager, storage_manager)
            session = session_mgr.get_session_status(current_user.id)
            
            if not session or not session.container_url:
                yield f"data: {json.dumps({'status': 'error', 'message': '会话不存在，请先启动会话'})}\n\n"
                return
            
            # 获取 AI 会话管理器（通过容器文件服务 API）
            ai_session_manager = get_ai_session_manager(session.container_url, current_user.id)
            
            # 加载会话上下文
            session_data = await ai_session_manager.load_session(request.session_id)
            
            if not session_data:
                yield f"data: {json.dumps({'status': 'error', 'message': f'会话不存在: {request.session_id}'})}\n\n"
                return
            
            # 构建消息历史
            messages = []
            for msg in session_data.get("messages", []):
                messages.append({
                    "role": msg.get("role"),
                    "content": msg.get("content")
                })
            
            # 构造显示消息（不包含RAG，仅用户问题+可选代码）
            display_message = request.message
            if request.context:
                display_message = f"上下文代码：\n```python\n{request.context}\n```\n\n问题：{request.message}"
            
            # 构造用于LLM的消息（根据use_rag参数决定是否包含RAG上下文）
            base_query = request.message
            if request.context:
                base_query = f"{base_query}\n\n代码：\n{request.context}"
            
            rag_ctx = ""
            if request.use_rag:
                rag_ctx = build_rag_context(current_user.id, base_query, notebook_id=None, k=4, max_chars=2000)
                
                # 打印RAG上下文（用于调试）
                logger.info(f"[RAG调试-流式] 用户查询: {base_query[:200]}...")
                logger.info(f"[RAG调试-流式] RAG上下文长度: {len(rag_ctx)} 字符")
                if rag_ctx:
                    logger.info(f"[RAG调试-流式] RAG上下文前500字符: {rag_ctx[:500]}...")
                else:
                    logger.info("[RAG调试-流式] 未检索到RAG上下文")
            else:
                logger.info(f"[RAG调试-流式] use_rag=False，跳过RAG检索，查询: {base_query[:200]}...")
            
            llm_message = display_message if display_message else request.message
            if rag_ctx:
                llm_message = f"{rag_ctx}\n\n{llm_message}"
            
            # 历史中追加显示消息（前端看不到RAG）
            messages.append({
                "role": "user",
                "content": display_message
            })
            
            # 保存用户消息
            await ai_session_manager.save_message(
                request.session_id,
                "user",
                display_message
            )
            
            # 调用 AI（流式）
            ai_client = get_ai_client()
            full_answer = ""
            chunk_count = 0
            
            try:
                # 使用包含RAG的消息进行实际调用
                llm_messages = list(messages[:-1]) + [{"role": "user", "content": llm_message}]
                logger.info(f"[AI流式] 准备调用AI，消息总数: {len(llm_messages)}, 最后一条消息长度: {len(llm_message)} 字符")
                logger.info(f"[AI流式] 用户消息: {request.message[:100]}...")
                logger.info(f"[AI流式] 是否有代码上下文: {bool(request.context)}")
                
                # 流式调用 AI
                async for chunk in ai_client.call_ai_stream(llm_messages):
                    if chunk:  # 确保 chunk 不为空
                        full_answer += chunk
                        chunk_count += 1
                        # 发送每个chunk
                        yield f"data: {json.dumps({'status': 'streaming', 'chunk': chunk})}\n\n"
                        # 添加小延迟以确保客户端能及时接收
                        await asyncio.sleep(0.01)
                
                logger.info(f"[AI流式] 接收完成，总chunk数: {chunk_count}, 总长度: {len(full_answer)} 字符")
                
                # 检查是否收到任何内容
                if not full_answer or not full_answer.strip():
                    error_msg = f"AI 未返回任何内容（chunk数: {chunk_count}），请检查 API 配置或稍后重试"
                    logger.warning(f"[AI流式] {error_msg}")
                    yield f"data: {json.dumps({'status': 'error', 'message': error_msg})}\n\n"
                    return
                
                # 流式传输完成后，保存完整回复
                await ai_session_manager.save_message(
                    request.session_id,
                    "assistant",
                    full_answer
                )
                
                # 发送完成信号
                yield f"data: {json.dumps({'status': 'done', 'message': ''})}\n\n"
                
            except ValueError as e:
                yield f"data: {json.dumps({'status': 'error', 'message': str(e)})}\n\n"
            except Exception as e:
                logger.error(f"AI 流式调用失败: {e}")
                yield f"data: {json.dumps({'status': 'error', 'message': f'AI 调用失败: {str(e)}'})}\n\n"
                
        except Exception as e:
            logger.error(f"流式聊天处理失败: {e}")
            yield f"data: {json.dumps({'status': 'error', 'message': f'处理失败: {str(e)}'})}\n\n"
    
    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no"  # 禁用nginx缓冲
        }
    )

