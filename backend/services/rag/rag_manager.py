"""
RAG管理器
统一管理所有向量存储和检索功能
"""

import os
import logging
from typing import List, Optional

from langchain_core.documents import Document

from .vector_store_global import GlobalVectorStore
from .vector_store_user import UserVectorStore
from .vector_store_notebook import NotebookVectorStore
from .retriever_factory import RetrieverFactory

logger = logging.getLogger(__name__)


class RAGManager:
    """RAG管理器"""
    
    def __init__(
        self,
        global_kb_path: str = "/home/cax/notebook_data/global_kb",
        user_base_path: str = "/home/cax/notebook_data"
    ):
        """
        初始化RAG管理器
        
        Args:
            global_kb_path: 全局知识库路径
            user_base_path: 用户卷基础路径
        """
        self.global_kb_path = global_kb_path
        self.user_base_path = user_base_path
        
        # 初始化全局向量存储
        self.global_store = GlobalVectorStore(
            persist_directory=os.path.join(global_kb_path, "vectors")
        )
        
        # 用户和笔记本存储按需创建
        self._user_stores = {}  # user_id -> UserVectorStore
        self._notebook_stores = {}  # (user_id, notebook_id) -> NotebookVectorStore
        
        logger.info("RAG管理器初始化完成")
    
    def _get_user_store(self, user_id: int) -> UserVectorStore:
        """获取或创建用户向量存储"""
        if user_id not in self._user_stores:
            self._user_stores[user_id] = UserVectorStore(
                user_id=user_id,
                base_path=self.user_base_path
            )
        return self._user_stores[user_id]
    
    def _get_notebook_store(
        self,
        user_id: int,
        notebook_id: str
    ) -> NotebookVectorStore:
        """获取或创建笔记本向量存储"""
        key = (user_id, notebook_id)
        if key not in self._notebook_stores:
            self._notebook_stores[key] = NotebookVectorStore(
                user_id=user_id,
                notebook_id=notebook_id,
                base_path=self.user_base_path
            )
        return self._notebook_stores[key]
    
    def search(
        self,
        user_id: int,
        query: str,
        notebook_id: Optional[str] = None,
        k: int = 4
    ) -> List[Document]:
        """
        搜索相关文档
        
        Args:
            user_id: 用户ID
            query: 查询文本
            notebook_id: 笔记本ID（可选）
            k: 返回的文档数量
            
        Returns:
            相关文档列表
        """
        try:
            # 获取用户存储
            user_store = self._get_user_store(user_id)
            
            # 获取笔记本存储（如果提供）
            notebook_store = None
            if notebook_id:
                notebook_store = self._get_notebook_store(user_id, notebook_id)
            
            # 使用组合检索
            retrieved_docs = RetrieverFactory.search_with_deduplication(
                global_store=self.global_store,
                user_store=user_store,
                notebook_store=notebook_store,
                query=query,
                k=k
            )
            
            logger.info(
                f"搜索完成: user_id={user_id}, notebook_id={notebook_id}, "
                f"返回 {len(retrieved_docs)} 个文档"
            )
            
            return retrieved_docs
            
        except Exception as e:
            logger.error(f"搜索失败: {e}")
            return []
    
    def add_to_user_kb(self, user_id: int, file_path: str) -> List[str]:
        """
        添加文件到用户知识库
        
        Args:
            user_id: 用户ID
            file_path: 文件路径
            
        Returns:
            文档ID列表
        """
        try:
            user_store = self._get_user_store(user_id)
            doc_ids = user_store.add_file(file_path)
            logger.info(
                f"添加文件到用户知识库: user_id={user_id}, "
                f"file={file_path}, doc_count={len(doc_ids)}"
            )
            return doc_ids
        except Exception as e:
            logger.error(f"添加文件到用户知识库失败: {e}")
            raise
    
    def add_to_global_kb(self, file_path: str) -> List[str]:
        """
        添加文件到全局知识库
        
        Args:
            file_path: 文件路径
            
        Returns:
            文档ID列表
        """
        try:
            doc_ids = self.global_store.add_file(file_path)
            logger.info(
                f"添加文件到全局知识库: file={file_path}, "
                f"doc_count={len(doc_ids)}"
            )
            return doc_ids
        except Exception as e:
            logger.error(f"添加文件到全局知识库失败: {e}")
            raise
    
    def embed_notebook_temp_context(
        self,
        user_id: int,
        notebook_id: str,
        cells: List[str]
    ) -> List[str]:
        """
        嵌入笔记本临时上下文
        
        Args:
            user_id: 用户ID
            notebook_id: 笔记本ID
            cells: 单元格内容列表
            
        Returns:
            文档ID列表
        """
        try:
            notebook_store = self._get_notebook_store(user_id, notebook_id)
            # 清空旧内容
            notebook_store.clear()
            # 添加新内容
            doc_ids = notebook_store.add_cells(cells)
            logger.info(
                f"嵌入笔记本上下文: user_id={user_id}, "
                f"notebook_id={notebook_id}, cell_count={len(cells)}, "
                f"doc_count={len(doc_ids)}"
            )
            return doc_ids
        except Exception as e:
            logger.error(f"嵌入笔记本上下文失败: {e}")
            raise
    
    def build_prompt(
        self,
        query: str,
        retrieved_docs: List[Document],
        max_context_length: int = 4000
    ) -> str:
        """
        构建提示词（可选辅助函数）
        
        Args:
            query: 查询文本
            retrieved_docs: 检索到的文档
            max_context_length: 最大上下文长度
            
        Returns:
            构建的提示词
        """
        context_parts = []
        current_length = 0
        
        for doc in retrieved_docs:
            doc_text = doc.page_content
            doc_length = len(doc_text)
            
            if current_length + doc_length > max_context_length:
                break
            
            context_parts.append(doc_text)
            current_length += doc_length
        
        context = "\n\n".join(context_parts)
        
        prompt = f"""基于以下上下文信息回答问题。如果上下文中没有相关信息，请说明你不知道。

上下文信息：
{context}

问题：{query}

回答："""
        
        return prompt
    
    def clear_notebook_context(self, user_id: int, notebook_id: str):
        """
        清空笔记本上下文
        
        Args:
            user_id: 用户ID
            notebook_id: 笔记本ID
        """
        try:
            notebook_store = self._get_notebook_store(user_id, notebook_id)
            notebook_store.clear()
            logger.info(
                f"清空笔记本上下文: user_id={user_id}, "
                f"notebook_id={notebook_id}"
            )
        except Exception as e:
            logger.error(f"清空笔记本上下文失败: {e}")
            raise

