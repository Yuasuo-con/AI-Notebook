# RAG 系统文档

## 概述

这是一个完整的 RAG (Retrieval Augmented Generation) 系统，用于 Notebook 平台的后端。系统支持多层次的向量存储和检索。

## 架构

### 核心组件

1. **RAGManager** - 主管理器，提供统一的API接口
2. **VectorStoreBase** - 向量存储基类
3. **GlobalVectorStore** - 全局知识库（所有用户共享）
4. **UserVectorStore** - 用户知识库（每个用户独立）
5. **NotebookVectorStore** - 笔记本临时知识库（按笔记本隔离）
6. **RetrieverFactory** - 检索器工厂，创建组合检索器
7. **FileLoader** - 文件加载器，支持多种文件格式

### 目录结构

```
/services/rag/
├── __init__.py
├── rag_manager.py          # RAG管理器主类
├── vector_store_base.py     # 向量存储基类
├── vector_store_global.py   # 全局向量存储
├── vector_store_user.py     # 用户向量存储
├── vector_store_notebook.py # 笔记本向量存储
├── retriever_factory.py     # 检索器工厂
├── file_loader.py          # 文件加载器
└── README.md               # 本文档
```

## 使用方式

### 初始化

```python
from services.rag import RAGManager

# 创建RAG管理器
rag_manager = RAGManager(
    global_kb_path="/data/global_kb",
    user_base_path="/mnt/users"
)
```

### 搜索文档

```python
# 基本搜索
docs = rag_manager.search(
    user_id=1,
    query="如何实现快速排序？",
    k=4
)

# 带笔记本上下文的搜索
docs = rag_manager.search(
    user_id=1,
    query="解释这段代码",
    notebook_id="notebook_123",
    k=4
)
```

### 添加文件到知识库

```python
# 添加到用户知识库
rag_manager.add_to_user_kb(
    user_id=1,
    file_path="/path/to/document.pdf"
)

# 添加到全局知识库
rag_manager.add_to_global_kb(
    file_path="/path/to/shared_document.md"
)
```

### 嵌入笔记本上下文

```python
# 嵌入笔记本单元格
cells = [
    "import pandas as pd",
    "df = pd.read_csv('data.csv')",
    "# 数据分析代码"
]

rag_manager.embed_notebook_temp_context(
    user_id=1,
    notebook_id="notebook_123",
    cells=cells
)
```

### 构建提示词（可选）

```python
# 检索文档
docs = rag_manager.search(user_id=1, query="Python装饰器")

# 构建提示词
prompt = rag_manager.build_prompt(
    query="什么是Python装饰器？",
    retrieved_docs=docs,
    max_context_length=4000
)
```

## 检索策略

系统使用加权组合检索：

- **全局知识库**: 权重 0.4
- **用户知识库**: 权重 0.4
- **笔记本知识库**: 权重 0.2

检索结果会自动去重，确保每个文档只返回一次。

## 支持的文件格式

- `.txt` - 纯文本文件
- `.md` - Markdown文件
- `.pdf` - PDF文件
- `.py` - Python源代码文件
- `.ipynb` - Jupyter Notebook文件（提取markdown和code cells）

## 存储路径

### 全局知识库
- 路径: `/data/global_kb/vectors/`
- 集合名: `global_kb`

### 用户知识库
- 路径: `/mnt/users/{user_id}/vectors/user_kb/`
- 集合名: `user_kb_{user_id}`

### 笔记本知识库
- 路径: `/mnt/users/{user_id}/vectors/notebooks/{notebook_id}/`
- 集合名: `notebook_{user_id}_{notebook_id}`

## 技术栈

- **LangChain** - 文档处理和检索框架
- **Chroma** - 向量数据库
- **OpenAI Embeddings** - 文本嵌入模型（默认: text-embedding-3-small）
- **RecursiveCharacterTextSplitter** - 文本分割器

## 配置

### 文本分割参数
- `chunk_size`: 1000 字符
- `chunk_overlap`: 200 字符

### 嵌入模型
- 默认模型: `text-embedding-3-small`
- 可通过 `VectorStoreBase` 的 `embedding_model` 参数修改

## 注意事项

1. **目录权限**: 确保应用有权限在 `/data/global_kb` 和 `/mnt/users` 下创建目录
2. **OpenAI API Key**: 需要在环境变量中设置 `OPENAI_API_KEY`
3. **依赖安装**: 需要安装以下包：
   - `langchain`
   - `langchain-openai`
   - `langchain-community`
   - `chromadb`
   - `pypdf` (用于PDF文件)

## 错误处理

系统包含完善的错误处理和日志记录。所有操作都会记录日志，便于调试和监控。

## 扩展性

系统设计为模块化，易于扩展：
- 可以轻松添加新的文件格式支持（在 `FileLoader` 中）
- 可以调整检索权重（在 `RetrieverFactory` 中）
- 可以更换嵌入模型（在 `VectorStoreBase` 中）

