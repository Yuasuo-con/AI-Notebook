"""
笔记本临时知识库向量存储
用于存储笔记本的临时上下文
"""

import os
import logging
from typing import List, Optional

from langchain_core.documents import Document


from .vector_store_base import VectorStoreBase

logger = logging.getLogger(__name__)


class NotebookVectorStore(VectorStoreBase):
    """笔记本临时知识库向量存储"""
    
    def __init__(
        self,
        user_id: int,
        notebook_id: str,
        base_path: str = "/home/cax/notebook_data"
    ):
        """
        初始化笔记本向量存储
        
        Args:
            user_id: 用户ID
            notebook_id: 笔记本ID
            base_path: 用户卷的基础路径
        """
        persist_dir = os.path.join(
            base_path,
            str(user_id),
            "vectors",
            "notebooks",
            notebook_id
        )
        collection_name = f"notebook_{user_id}_{notebook_id}"
        
        super().__init__(
            persist_directory=persist_dir,
            collection_name=collection_name
        )
        self.user_id = user_id
        self.notebook_id = notebook_id
        logger.info(
            f"笔记本向量存储初始化: user_id={user_id}, "
            f"notebook_id={notebook_id}, path={persist_dir}"
        )
    
    def get_retriever(self, k: int = 4, **kwargs):
        """
        获取检索器
        
        Args:
            k: 返回的文档数量
            **kwargs: 其他参数
            
        Returns:
            LangChain检索器
        """
        if not self.vector_store:
            return None
        
        return self.vector_store.as_retriever(
            search_kwargs={"k": k}
        )
    
    def add_cells(self, cells: List[str]) -> List[str]:
        """
        添加笔记本单元格到向量存储
        
        Args:
            cells: 单元格内容列表
            
        Returns:
            文档ID列表
        """
        documents = []
        
        for idx, cell_content in enumerate(cells):
            if not cell_content.strip():
                continue
            
            doc = Document(
                page_content=cell_content,
                metadata={
                    'kb_type': 'notebook',
                    'user_id': self.user_id,
                    'notebook_id': self.notebook_id,
                    'cell_index': idx,
                    'source': f"notebook_{self.notebook_id}_cell_{idx}"
                }
            )
            documents.append(doc)
        
        if not documents:
            logger.warning("没有有效的单元格内容")
            return []
        
        return self.add_documents(documents)
    
    def clear(self):
        """清空笔记本向量存储"""
        try:
            self.delete_collection()
            # 重新创建
            self._load_or_create_store()
            logger.info(f"清空笔记本向量存储: notebook_id={self.notebook_id}")
        except Exception as e:
            logger.error(f"清空笔记本向量存储失败: {e}")
            raise

