"""
检索器工厂
创建组合检索器，合并多个向量存储的检索结果
"""

import logging
from typing import List, Optional

from langchain_core.documents import Document
from langchain_classic.retrievers import EnsembleRetriever

from .vector_store_global import GlobalVectorStore
from .vector_store_user import UserVectorStore
from .vector_store_notebook import NotebookVectorStore

logger = logging.getLogger(__name__)


class RetrieverFactory:
    """检索器工厂"""
    
    # 权重配置
    GLOBAL_WEIGHT = 0.4
    USER_WEIGHT = 0.4
    NOTEBOOK_WEIGHT = 0.2
    
    @staticmethod
    def create_ensemble_retriever(
        global_store: Optional[GlobalVectorStore],
        user_store: Optional[UserVectorStore],
        notebook_store: Optional[NotebookVectorStore],
        k: int = 4
    ) -> Optional[EnsembleRetriever]:
        """
        创建组合检索器
        
        Args:
            global_store: 全局向量存储
            user_store: 用户向量存储
            notebook_store: 笔记本向量存储
            k: 每个检索器返回的文档数量
            
        Returns:
            组合检索器
        """
        retrievers = []
        weights = []
        
        # 添加全局检索器
        if global_store:
            global_retriever = global_store.get_retriever(k=k)
            if global_retriever:
                retrievers.append(global_retriever)
                weights.append(RetrieverFactory.GLOBAL_WEIGHT)
        
        # 添加用户检索器
        if user_store:
            user_retriever = user_store.get_retriever(k=k)
            if user_retriever:
                retrievers.append(user_retriever)
                weights.append(RetrieverFactory.USER_WEIGHT)
        
        # 添加笔记本检索器
        if notebook_store:
            notebook_retriever = notebook_store.get_retriever(k=k)
            if notebook_retriever:
                retrievers.append(notebook_retriever)
                weights.append(RetrieverFactory.NOTEBOOK_WEIGHT)
        
        if not retrievers:
            logger.warning("没有可用的检索器")
            return None
        
        # 归一化权重
        total_weight = sum(weights)
        if total_weight > 0:
            weights = [w / total_weight for w in weights]
        
        try:
            ensemble_retriever = EnsembleRetriever(
                retrievers=retrievers,
                weights=weights
            )
            logger.info(f"创建组合检索器: {len(retrievers)} 个检索器")
            return ensemble_retriever
        except Exception as e:
            logger.error(f"创建组合检索器失败: {e}")
            return None
    
    @staticmethod
    def search_with_deduplication(
        global_store: Optional[GlobalVectorStore],
        user_store: Optional[UserVectorStore],
        notebook_store: Optional[NotebookVectorStore],
        query: str,
        k: int = 4,
        min_similarity: float = 0.5,  # 最小相似度阈值（距离越小越相似）
        max_similarity: float = 0.85  # 最大相似度阈值（过滤掉太相似的内容，可能是查询本身）
    ) -> List[Document]:
        """
        搜索并合并结果，去重，并根据相似度分数过滤
        
        Args:
            global_store: 全局向量存储
            user_store: 用户向量存储
            notebook_store: 笔记本向量存储
            query: 查询文本
            k: 每个存储返回的文档数量
            min_similarity: 最小相似度阈值（距离），低于此值的文档被认为不相关
            max_similarity: 最大相似度阈值（距离），高于此值的文档可能是查询本身或重复内容
            
        Returns:
            去重并过滤后的文档列表
        """
        all_docs_with_scores = []
        seen_content = set()
        
        # 从全局存储搜索（带分数）
        if global_store:
            try:
                global_results = global_store.search_with_score(
                    query, 
                    k=int(k * RetrieverFactory.GLOBAL_WEIGHT * 3)
                )
                for doc, score in global_results:
                    # score是距离，越小越相似
                    # 过滤掉距离太大（不相关）或太小（可能是查询本身）的文档
                    if min_similarity <= score <= max_similarity:
                        content_hash = hash(doc.page_content)
                        if content_hash not in seen_content:
                            seen_content.add(content_hash)
                            all_docs_with_scores.append((doc, score))
            except Exception as e:
                logger.warning(f"全局存储搜索失败，使用无分数搜索: {e}")
                # 降级到无分数搜索
                global_docs = global_store.search(query, k=int(k * RetrieverFactory.GLOBAL_WEIGHT * 2.5))
                for doc in global_docs:
                    content_hash = hash(doc.page_content)
                    if content_hash not in seen_content:
                        seen_content.add(content_hash)
                        all_docs_with_scores.append((doc, 0.5))  # 默认分数
        
        # 从用户存储搜索（带分数）
        if user_store:
            try:
                user_results = user_store.search_with_score(
                    query, 
                    k=int(k * RetrieverFactory.USER_WEIGHT * 3)
                )
                for doc, score in user_results:
                    if min_similarity <= score <= max_similarity:
                        content_hash = hash(doc.page_content)
                        if content_hash not in seen_content:
                            seen_content.add(content_hash)
                            all_docs_with_scores.append((doc, score))
            except Exception as e:
                logger.warning(f"用户存储搜索失败，使用无分数搜索: {e}")
                # 降级到无分数搜索
                user_docs = user_store.search(query, k=int(k * RetrieverFactory.USER_WEIGHT * 2.5))
                for doc in user_docs:
                    content_hash = hash(doc.page_content)
                    if content_hash not in seen_content:
                        seen_content.add(content_hash)
                        all_docs_with_scores.append((doc, 0.5))  # 默认分数
        
        # 从笔记本存储搜索（带分数）
        if notebook_store:
            try:
                notebook_results = notebook_store.search_with_score(
                    query, 
                    k=int(k * RetrieverFactory.NOTEBOOK_WEIGHT * 3)
                )
                for doc, score in notebook_results:
                    if min_similarity <= score <= max_similarity:
                        content_hash = hash(doc.page_content)
                        if content_hash not in seen_content:
                            seen_content.add(content_hash)
                            all_docs_with_scores.append((doc, score))
            except Exception as e:
                logger.warning(f"笔记本存储搜索失败，使用无分数搜索: {e}")
                # 降级到无分数搜索
                notebook_docs = notebook_store.search(query, k=int(k * RetrieverFactory.NOTEBOOK_WEIGHT * 2.5))
                for doc in notebook_docs:
                    content_hash = hash(doc.page_content)
                    if content_hash not in seen_content:
                        seen_content.add(content_hash)
                        all_docs_with_scores.append((doc, 0.5))  # 默认分数
        
        # 按相似度分数排序（距离越小越相似，排在前面）
        all_docs_with_scores.sort(key=lambda x: x[1])
        
        # 记录过滤信息
        filtered_count = len(all_docs_with_scores)
        if filtered_count > 0:
            logger.info(
                f"RAG检索: 查询='{query[:100]}...', "
                f"找到 {filtered_count} 个相关文档, "
                f"相似度范围: {all_docs_with_scores[0][1]:.3f} - {all_docs_with_scores[-1][1]:.3f}"
            )
        
        # 返回文档（按相似度排序，取前k个）
        return [doc for doc, score in all_docs_with_scores[:k]]

