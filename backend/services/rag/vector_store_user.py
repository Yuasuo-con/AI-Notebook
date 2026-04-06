"""
用户知识库向量存储
每个用户独立的个人知识库
"""

import os
import logging
from typing import List

from langchain_core.documents import Document

from .vector_store_base import VectorStoreBase

logger = logging.getLogger(__name__)


class UserVectorStore(VectorStoreBase):
    """用户知识库向量存储"""
    
    def __init__(self, user_id: int, base_path: str = "/mnt/users"):
        """
        初始化用户向量存储
        
        Args:
            user_id: 用户ID
            base_path: 用户卷的基础路径
        """
        persist_dir = os.path.join(base_path, str(user_id), "vectors", "user_kb")
        collection_name = f"user_kb_{user_id}"
        
        super().__init__(
            persist_directory=persist_dir,
            collection_name=collection_name
        )
        self.user_id = user_id
        logger.info(f"用户向量存储初始化: user_id={user_id}, path={persist_dir}")
    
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
    
    def add_file(self, file_path: str) -> List[str]:
        """
        添加文件到用户知识库
        
        Args:
            file_path: 文件路径
            
        Returns:
            文档ID列表
        """
        from .file_loader import FileLoader
        
        try:
            documents = FileLoader.load_file(file_path)
            # 添加文件路径和用户ID到元数据
            for doc in documents:
                doc.metadata['source_file'] = file_path
                doc.metadata['kb_type'] = 'user'
                doc.metadata['user_id'] = self.user_id
            
            return self.add_documents(documents)
        except Exception as e:
            logger.error(f"添加文件到用户知识库失败 {file_path}: {e}")
            raise

