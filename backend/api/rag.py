"""
RAG 相关后端路由
提供搜索、用户/全局KB入库、笔记本临时上下文嵌入/清空等接口
"""

from typing import List, Optional, Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Body
from sqlalchemy.orm import Session

from db.auth import get_current_user
from db.database import get_db, User
from services.rag.rag_manager import RAGManager
from config.settings import BIND_MOUNT_BASE

router = APIRouter(prefix="/rag", tags=["RAG"])

# 单例 RAG 管理器（基于绑定目录）
_rag_manager: Optional[RAGManager] = None


def get_rag_manager() -> RAGManager:
    global _rag_manager
    if _rag_manager is None:
        global_kb = f"{BIND_MOUNT_BASE}/global_kb"
        user_base = BIND_MOUNT_BASE
        _rag_manager = RAGManager(global_kb_path=global_kb, user_base_path=user_base)
    return _rag_manager


@router.post("/search")
async def rag_search(
    payload: Dict[str, Any] = Body(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    搜索RAG：入参:
    {
      "query": "问题",
      "notebook_id": "可选",
      "k": 4
    }
    """
    query = str(payload.get("query", "") or "")
    if not query.strip():
        raise HTTPException(status_code=400, detail="query 不能为空")
    notebook_id = payload.get("notebook_id") or None
    k = int(payload.get("k", 4) or 4)

    rag = get_rag_manager()
    docs = rag.search(user_id=current_user.id, query=query, notebook_id=notebook_id, k=k)
    result = []
    for d in docs:
        result.append(
            {
                "content": d.page_content,
                "metadata": getattr(d, "metadata", {}),
            }
        )
    return {"status": "ok", "count": len(result), "data": result}


@router.post("/user/add_file")
async def rag_add_user_file(
    payload: Dict[str, Any] = Body(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    添加文件到用户KB：入参
    { "path": "/home/cax/notebook_data/user_1/xxx.txt" 或者相对路径 }
    相对路径将基于用户目录组装：{BIND_MOUNT_BASE}/{user_id}/{path}
    """
    path = str(payload.get("path", "") or "").strip()
    if not path:
        raise HTTPException(status_code=400, detail="path 不能为空")

    # 允许相对路径（相对用户根）
    if not path.startswith("/"):
        path = f"{BIND_MOUNT_BASE}/{current_user.id}/{path}"

    rag = get_rag_manager()
    try:
        ids = rag.add_to_user_kb(current_user.id, path)
        return {"status": "ok", "count": len(ids), "ids": ids}
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"添加失败: {e}")


@router.post("/global/add_file")
async def rag_add_global_file(
    payload: Dict[str, Any] = Body(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    添加文件到全局KB：入参 { "path": "/home/cax/notebook_data/global_kb/xxx.txt" }
    """
    path = str(payload.get("path", "") or "").strip()
    if not path:
        raise HTTPException(status_code=400, detail="path 不能为空")

    rag = get_rag_manager()
    try:
        ids = rag.add_to_global_kb(path)
        return {"status": "ok", "count": len(ids), "ids": ids}
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"添加失败: {e}")


@router.post("/notebook/embed")
async def rag_embed_notebook(
    payload: Dict[str, Any] = Body(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    嵌入笔记本临时上下文：
    {
      "notebook_id": "nb-1",
      "cells": ["code or markdown", "..."]
    }
    """
    notebook_id = str(payload.get("notebook_id", "") or "").strip()
    cells = payload.get("cells") or []
    if not notebook_id:
        raise HTTPException(status_code=400, detail="notebook_id 不能为空")
    if not isinstance(cells, list):
        raise HTTPException(status_code=400, detail="cells 必须是数组")

    # 强制转字符串列表
    s_cells: List[str] = [str(c or "") for c in cells if str(c or "").strip()]
    rag = get_rag_manager()
    try:
        ids = rag.embed_notebook_temp_context(current_user.id, notebook_id, s_cells)
        return {"status": "ok", "count": len(ids), "ids": ids}
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"嵌入失败: {e}")


@router.delete("/notebook/{notebook_id}/clear")
async def rag_clear_notebook(
    notebook_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """清空笔记本临时知识库"""
    rag = get_rag_manager()
    try:
        rag.clear_notebook_context(current_user.id, notebook_id)
        return {"status": "ok", "message": "cleared"}
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"清空失败: {e}")


