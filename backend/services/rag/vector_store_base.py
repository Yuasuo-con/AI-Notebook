"""
向量存储基类
提供通用的向量存储接口
"""

import os
import logging
from abc import ABC, abstractmethod
from typing import List, Optional
from langchain_core.documents import Document

from .hunyuan_openai_embeddings import HunyuanOpenAIEmbeddings
from config.settings import (
    HUNYUAN_API_KEY,
    HUNYUAN_OPENAI_BASE,
    HUNYUAN_EMBEDDING_MODEL,
)

from langchain_text_splitters import RecursiveCharacterTextSplitter  # >=0.2

from langchain_chroma import Chroma

logger = logging.getLogger(__name__)


class VectorStoreBase(ABC):
    """向量存储基类"""
    
    def __init__(
        self,
        persist_directory: str,
        collection_name: str,
        embedding_model: str = "text-embedding-3-small"
    ):
        """
        初始化向量存储
        
        Args:
            persist_directory: 持久化目录
            collection_name: Chroma集合名称
            embedding_model: OpenAI嵌入模型名称
        """
        self.persist_directory = persist_directory
        self.collection_name = collection_name
        self.embedding_model = embedding_model
        
        # 确保目录存在
        os.makedirs(persist_directory, exist_ok=True)
        
        # 初始化嵌入模型（使用混元 OpenAI 兼容接口）
        embed_model = HUNYUAN_EMBEDDING_MODEL or embedding_model
        self.embeddings = HunyuanOpenAIEmbeddings(api_key=HUNYUAN_API_KEY, base_url=HUNYUAN_OPENAI_BASE, model=embed_model)
        
        # 初始化文本分割器
        self.text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=1000,
            chunk_overlap=200,
            length_function=len,
        )
        
        # 初始化向量存储
        self.vector_store: Optional[Chroma] = None
        self._load_or_create_store()
    
    def _load_or_create_store(self):
        """加载或创建向量存储"""
        try:
            # 尝试加载现有的向量存储
            if os.path.exists(self.persist_directory) and os.listdir(self.persist_directory):
                try:
                    self.vector_store = Chroma(
                        persist_directory=self.persist_directory,
                        collection_name=self.collection_name,
                        embedding_function=self.embeddings
                    )
                    logger.info(f"加载向量存储: {self.persist_directory}")
                except Exception as load_error:
                    logger.warning(f"加载向量存储失败，创建新的: {load_error}")
                    # 如果加载失败，创建新的
                    self.vector_store = Chroma(
                        persist_directory=self.persist_directory,
                        collection_name=self.collection_name,
                        embedding_function=self.embeddings
                    )
                    logger.info(f"创建新向量存储: {self.persist_directory}")
            else:
                # 创建新的向量存储
                self.vector_store = Chroma(
                    persist_directory=self.persist_directory,
                    collection_name=self.collection_name,
                    embedding_function=self.embeddings
                )
                logger.info(f"创建新向量存储: {self.persist_directory}")
        except Exception as e:
            logger.error(f"初始化向量存储失败: {e}")
            # 如果初始化失败，尝试创建新的
            try:
                self.vector_store = Chroma(
                    persist_directory=self.persist_directory,
                    collection_name=self.collection_name,
                    embedding_function=self.embeddings
                )
            except Exception as final_error:
                logger.error(f"无法创建向量存储: {final_error}")
                self.vector_store = None
    
    def add_documents(self, documents: List[Document]) -> List[str]:
        """
        添加文档到向量存储
        
        Args:
            documents: Document列表
            
        Returns:
            文档ID列表
        """
        if not documents:
            return []
        
        # 分割文档
        split_docs = self.text_splitter.split_documents(documents)
        
        if not split_docs:
            logger.warning("分割后的文档为空")
            return []
        
        # 添加到向量存储
        try:
            # 确保传入 embedding 的均为字符串
            texts: List[str] = [str(d.page_content or "") for d in split_docs]
            metadatas = [dict(d.metadata) if getattr(d, "metadata", None) else {} for d in split_docs]
            ids = self.vector_store.add_texts(texts=texts, metadatas=metadatas)
            # 持久化（Chroma会自动持久化，但显式调用确保数据保存）
            try:
                if hasattr(self.vector_store, 'persist'):
                    self.vector_store.persist()
            except Exception as persist_error:
                logger.warning(f"持久化向量存储失败（可能已自动保存）: {persist_error}")
            logger.info(f"添加了 {len(ids)} 个文档块到向量存储")
            return ids
        except Exception as e:
            logger.error(f"添加文档失败: {e}")
            raise
    
    def search(self, query: str, k: int = 4) -> List[Document]:
        """
        搜索相似文档
        
        Args:
            query: 查询文本
            k: 返回的文档数量
            
        Returns:
            相似文档列表
        """
        if not self.vector_store:
            logger.warning("向量存储未初始化")
            return []
        
        try:
            # 使用相似度搜索
            docs = self.vector_store.similarity_search(query, k=k)
            return docs
        except Exception as e:
            logger.error(f"搜索失败: {e}")
            return []
    
    def search_with_score(self, query: str, k: int = 4) -> List[tuple]:
        """
        搜索相似文档（带分数）
        
        Args:
            query: 查询文本
            k: 返回的文档数量
            
        Returns:
            (Document, score) 元组列表
        """
        if not self.vector_store:
            logger.warning("向量存储未初始化")
            return []
        
        try:
            results = self.vector_store.similarity_search_with_score(query, k=k)
            return results
        except Exception as e:
            logger.error(f"搜索失败: {e}")
            return []
    
    def delete_collection(self):
        """删除整个集合"""
        if self.vector_store:
            try:
                # Chroma没有直接的delete方法，需要删除持久化目录
                import shutil
                if os.path.exists(self.persist_directory):
                    shutil.rmtree(self.persist_directory)
                logger.info(f"删除向量存储: {self.persist_directory}")
            except Exception as e:
                logger.error(f"删除向量存储失败: {e}")
    
    @abstractmethod
    def get_retriever(self, k: int = 4, **kwargs):
        """获取检索器（子类实现）"""
        pass

