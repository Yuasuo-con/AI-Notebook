"""
全局知识库向量存储
所有用户共享的全局知识库
"""

import os
import logging
from typing import List

from langchain_core.documents import Document

from langchain_community.vectorstores import Chroma
from .vector_store_base import VectorStoreBase

logger = logging.getLogger(__name__)


class GlobalVectorStore(VectorStoreBase):
    """全局知识库向量存储"""
    
    DEFAULT_PERSIST_DIR = "/home/cax/notebook_data/global_kb/vectors"
    COLLECTION_NAME = "global_kb"
    
    def __init__(self, persist_directory: str = None):
        """
        初始化全局向量存储
        
        Args:
            persist_directory: 持久化目录，默认为 /data/global_kb/vectors
        """
        persist_dir = persist_directory or self.DEFAULT_PERSIST_DIR
        super().__init__(
            persist_directory=persist_dir,
            collection_name=self.COLLECTION_NAME
        )
        logger.info(f"全局向量存储初始化: {persist_dir}")
    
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
        添加文件到全局知识库
        
        Args:
            file_path: 文件路径
            
        Returns:
            文档ID列表
        """
        from .file_loader import FileLoader
        
        try:
            documents = FileLoader.load_file(file_path)
            # 添加文件路径到元数据
            for doc in documents:
                doc.metadata['source_file'] = file_path
                doc.metadata['kb_type'] = 'global'
            
            return self.add_documents(documents)
        except Exception as e:
            logger.error(f"添加文件到全局知识库失败 {file_path}: {e}")
            raise

