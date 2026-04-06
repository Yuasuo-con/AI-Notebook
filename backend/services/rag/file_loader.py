"""
文件加载器模块
支持多种文件格式的加载和解析
"""

import os
import json
import logging
from typing import List, Optional
from pathlib import Path
from langchain_community.document_loaders import (
    TextLoader,
    PyPDFLoader,
)
try:
    from langchain_core.documents import Document
except ImportError:
    from langchain.schema import Document

logger = logging.getLogger(__name__)


class FileLoader:
    """文件加载器，支持多种文件格式"""
    
    SUPPORTED_EXTENSIONS = {'.txt', '.md', '.pdf', '.py', '.ipynb'}
    
    @staticmethod
    def load_file(file_path: str) -> List[Document]:
        """
        加载文件并返回Document列表
        
        Args:
            file_path: 文件路径
            
        Returns:
            Document列表
            
        Raises:
            ValueError: 如果文件格式不支持
            FileNotFoundError: 如果文件不存在
        """
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"文件不存在: {file_path}")
        
        file_ext = Path(file_path).suffix.lower()
        
        if file_ext not in FileLoader.SUPPORTED_EXTENSIONS:
            raise ValueError(f"不支持的文件格式: {file_ext}")
        
        try:
            if file_ext == '.txt':
                return FileLoader._load_text(file_path)
            elif file_ext == '.md':
                return FileLoader._load_markdown(file_path)
            elif file_ext == '.pdf':
                return FileLoader._load_pdf(file_path)
            elif file_ext == '.py':
                return FileLoader._load_python(file_path)
            elif file_ext == '.ipynb':
                return FileLoader._load_notebook(file_path)
            else:
                raise ValueError(f"未实现的文件格式: {file_ext}")
        except Exception as e:
            logger.error(f"加载文件失败 {file_path}: {e}")
            raise
    
    @staticmethod
    def _load_text(file_path: str) -> List[Document]:
        """加载文本文件"""
        loader = TextLoader(file_path, encoding='utf-8')
        return loader.load()
    
    @staticmethod
    def _load_markdown(file_path: str) -> List[Document]:
        """加载Markdown文件"""
        # 使用TextLoader加载Markdown文件
        loader = TextLoader(file_path, encoding='utf-8')
        docs = loader.load()
        # 添加元数据标识这是Markdown文件
        for doc in docs:
            doc.metadata['file_type'] = 'markdown'
            doc.metadata['file_name'] = os.path.basename(file_path)
        return docs
    
    @staticmethod
    def _load_pdf(file_path: str) -> List[Document]:
        """加载PDF文件"""
        loader = PyPDFLoader(file_path)
        return loader.load()
    
    @staticmethod
    def _load_python(file_path: str) -> List[Document]:
        """加载Python文件"""
        loader = TextLoader(file_path, encoding='utf-8')
        docs = loader.load()
        # 添加元数据标识这是Python代码
        for doc in docs:
            doc.metadata['file_type'] = 'python'
            doc.metadata['file_name'] = os.path.basename(file_path)
        return docs
    
    @staticmethod
    def _load_notebook(file_path: str) -> List[Document]:
        """
        加载Jupyter Notebook文件
        提取markdown和code cells
        """
        with open(file_path, 'r', encoding='utf-8') as f:
            notebook_data = json.load(f)
        
        documents = []
        cells = notebook_data.get('cells', [])
        
        for idx, cell in enumerate(cells):
            cell_type = cell.get('cell_type', '')
            source = cell.get('source', [])
            
            # 将source列表合并为字符串
            if isinstance(source, list):
                content = ''.join(source)
            else:
                content = str(source)
            
            if not content.strip():
                continue
            
            # 创建Document
            metadata = {
                'file_name': os.path.basename(file_path),
                'cell_type': cell_type,
                'cell_index': idx,
                'file_type': 'notebook'
            }
            
            # 为markdown和code cells创建不同的前缀
            if cell_type == 'markdown':
                prefix = f"# Markdown Cell {idx}\n\n"
            elif cell_type == 'code':
                prefix = f"# Code Cell {idx}\n\n```python\n"
                suffix = "\n```"
                content = prefix + content + suffix
            else:
                prefix = f"# {cell_type.capitalize()} Cell {idx}\n\n"
            
            if cell_type != 'code':
                content = prefix + content
            
            doc = Document(
                page_content=content,
                metadata=metadata
            )
            documents.append(doc)
        
        if not documents:
            # 如果没有提取到内容，创建一个空文档
            documents.append(Document(
                page_content=f"Notebook file: {os.path.basename(file_path)}",
                metadata={'file_name': os.path.basename(file_path), 'file_type': 'notebook'}
            ))
        
        return documents
    
    @staticmethod
    def is_supported(file_path: str) -> bool:
        """检查文件格式是否支持"""
        file_ext = Path(file_path).suffix.lower()
        return file_ext in FileLoader.SUPPORTED_EXTENSIONS

