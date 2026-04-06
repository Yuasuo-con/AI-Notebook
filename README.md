# AI Notebook Platform

一个容器化的多用户 AI Notebook 平台，支持在线代码执行、AI 助手和 RAG 知识库功能。

## 📋 项目简介

AI Notebook 是一个现代化的在线编程环境，每个用户拥有独立的 Docker 容器，实现完全隔离的执行环境。平台集成了 AI 助手和 RAG（检索增强生成）功能，为用户提供智能的代码辅助和知识检索能力。

### ✨ 核心特性

- 🔐 **多用户隔离**：基于 Docker 容器的完全隔离环境
- 🚀 **实时代码执行**：支持 Python 代码在线执行和结果展示
- 🤖 **AI 助手集成**：内置 AI 聊天助手，提供代码解释和优化建议
- 📚 **RAG 知识库**：支持个人和全局知识库的文档检索与问答
- 📁 **文件管理**：完整的文件 CRUD 操作，支持多种文件格式
- 🎨 **现代化界面**：基于 Next.js + TailwindCSS 的响应式设计
- 💾 **数据持久化**：Docker Volume 自动保存用户数据
- 🔒 **安全认证**：JWT Token 认证机制，保障数据安全

## 🏗️ 技术架构

```
┌─────────────────────────────────────────────┐
│              Frontend (Next.js)             │
│  - Monaco Editor (代码编辑器)                │
│  - React Components                         │
│  - Authentication & State Management        │
└──────────────┬──────────────────────────────┘
               │ REST API
┌──────────────▼──────────────────────────────┐
│          Backend (FastAPI)                  │
│  - User Authentication (JWT)                │
│  - Container Management (Docker SDK)        │
│  - Session Management                       │
│  - RAG Service (向量检索)                    │
│  - Storage Management (Volume/S3)           │
└──────────────┬──────────────────────────────┘
               │ Docker API
┌──────────────▼──────────────────────────────┐
│       User Containers (Isolated)            │
│  - Jupyter Kernel                           │
│  - File System API                          │
│  - Pre-installed Libraries:                 │
│    • PyTorch, NumPy, Pandas                 │
│    • Matplotlib, Seaborn, Plotly            │
│    • OpenCV, Pillow                         │
│    • TensorBoard, WandB                     │
└─────────────────────────────────────────────┘
```

## 📦 项目结构

```
AI Notebook/
├── backend/                 # FastAPI 后端服务
│   ├── agent/              # Agent 客户端和会话管理
│   ├── api/                # API 路由（认证、AI、RAG）
│   ├── config/             # 配置管理
│   ├── db/                 # 数据库模型和操作
│   ├── models/             # Pydantic 数据模型
│   ├── services/           # 业务逻辑服务
│   │   ├── rag/            # RAG 相关服务
│   │   ├── container.py    # 容器管理服务
│   │   ├── session.py      # 会话管理服务
│   │   └── storage.py      # 存储管理服务
│   ├── utils/              # 工具函数
│   ├── main.py             # 应用入口
│   └── requirements.txt    # Python 依赖
│
├── frontend/               # Next.js 前端应用
│   ├── app/                # Next.js App Router 页面
│   ├── components/         # React 组件
│   │   ├── AIAssistant.tsx     # AI 助手组件
│   │   ├── FileExplorer.tsx    # 文件管理器
│   │   ├── FileViewer.tsx      # 文件查看器
│   │   └── NotebookCell.tsx    # Notebook 单元格
│   ├── contexts/           # React Context
│   ├── lib/                # 工具库（API 客户端）
│   ├── types/              # TypeScript 类型定义
│   └── package.json        # Node.js 依赖
│
└── container/              # 用户容器镜像
    ├── Dockerfile          # 容器构建文件
    ├── app.py              # 容器内服务
    ├── start.sh            # 启动脚本
    └── *.ipynb             # 示例 Notebook
```

## 🚀 快速开始

### 前置要求

- Docker & Docker Compose
- Python 3.9+
- Node.js 18+
- npm 或 yarn

### 1. 克隆项目

```bash
git clone <repository-url>
cd "AI Notebook"
```

### 2. 构建容器镜像

```bash
cd container
docker build -t notebook-agent:latest .
cd ..
```

### 3. 配置后端

```bash
cd backend
pip install -r requirements.txt

# 复制并编辑环境变量
cp .env.example .env
# 编辑 .env 文件，设置 SECRET_KEY 等配置
```

### 4. 启动后端服务

```bash
cd backend
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

访问 API 文档：http://localhost:8000/docs

### 5. 配置并启动前端

```bash
cd frontend
npm install

# 创建环境变量
echo "NEXT_PUBLIC_API_URL=http://localhost:8000" > .env.local

# 启动开发服务器
npm run dev
```

访问应用：http://localhost:3000

## 📡 API 使用指南

### 用户认证

#### 注册用户
```bash
curl -X POST "http://localhost:8000/register" \
  -H "Content-Type: application/json" \
  -d '{
    "username": "testuser",
    "password": "test123"
  }'
```

#### 登录获取 Token
```bash
curl -X POST "http://localhost:8000/login" \
  -H "Content-Type: application/json" \
  -d '{
    "username": "testuser",
    "password": "test123"
  }'
```

### 会话管理

#### 启动会话（创建容器）
```bash
curl -X POST "http://localhost:8000/session/start" \
  -H "Authorization: Bearer <your-token>"
```

#### 执行代码
```bash
curl -X POST "http://localhost:8000/notebook/run" \
  -H "Authorization: Bearer <your-token>" \
  -H "Content-Type: application/json" \
  -d '{
    "code": "print(\"Hello, World!\")"
  }'
```

#### 停止会话
```bash
curl -X POST "http://localhost:8000/session/stop" \
  -H "Authorization: Bearer <your-token>"
```

更多 API 详情请访问 [后端 API 文档](backend/README.md)。

## 🤖 AI 功能

### AI 助手
- 代码解释和优化建议
- 错误调试帮助
- 编程问题解答

### RAG 知识库
- **个人知识库**：用户上传文档，建立个人知识索引
- **全局知识库**：管理员维护的共享知识库
- **智能检索**：基于向量相似度的文档检索
- **上下文问答**：结合检索结果生成精准回答

支持的文档格式：PDF、Word、Markdown、TXT 等

## 💾 数据存储

### Docker Volume
- 每个用户拥有独立的 Volume：`user_{user_id}_vol`
- 挂载路径：容器内的 `/home/notebook`
- 数据持久化：容器停止后数据不丢失
- 自动复用：再次登录时自动挂载现有 Volume

### 数据库
- 默认使用 SQLite（开发环境）
- 生产环境建议使用 PostgreSQL
- 存储用户信息、会话状态等元数据

## 🔐 安全特性

- JWT Token 认证
- bcrypt 密码加密
- 容器间完全隔离
- 每个容器独立认证 token
- CORS 跨域保护

## 🧪 测试

### 后端测试
```bash
cd backend
pytest
```

### 前端测试
```bash
cd frontend
npm test
```

## 📝 开发指南

### 后端开发

详见 [后端开发文档](backend/README.md)

主要模块：
- `agent/` - Agent 客户端
- `api/` - API 路由
- `services/` - 业务逻辑
- `db/` - 数据库操作

### 前端开发

详见 [前端开发文档](frontend/README.md)

主要组件：
- `NotebookCell` - 代码/Markdown 单元格
- `AIAssistant` - AI 聊天助手
- `FileExplorer` - 文件管理器
- `AuthContext` - 认证状态管理

### 容器开发

详见 [容器服务文档](container/README.md)

预装库：
- **深度学习**：PyTorch 2.9.0 (CUDA 12.6)
- **数据处理**：NumPy, Pandas, SciPy
- **可视化**：Matplotlib, Seaborn, Plotly, Bokeh
- **图像处理**：OpenCV, Pillow, scikit-image
- **实验跟踪**：TensorBoard, Weights & Biases

## 🐛 故障排查

### 常见问题

#### 1. Docker 连接失败
```bash
# 检查 Docker 是否运行
docker ps

# 重启 Docker 服务
sudo systemctl restart docker
```

#### 2. 端口冲突
后端默认使用 8000 端口，前端使用 3000 端口。如有冲突，修改相应配置。

#### 3. 容器启动失败
```bash
# 查看容器日志
docker logs <container-id>

# 检查镜像是否存在
docker images | grep notebook-agent
```

#### 4. API 请求失败
- 检查后端服务是否运行
- 检查 `NEXT_PUBLIC_API_URL` 环境变量
- 查看浏览器控制台错误信息

更多问题请参考各子模块的 README 文档。

## 📄 许可证

MIT License

## 👥 贡献指南

欢迎提交 Issue 和 Pull Request！

1. Fork 本仓库
2. 创建特性分支 (`git checkout -b feature/AmazingFeature`)
3. 提交更改 (`git commit -m 'Add some AmazingFeature'`)
4. 推送到分支 (`git push origin feature/AmazingFeature`)
5. 开启 Pull Request

## 📞 联系方式

如有问题或建议，请通过以下方式联系：
- 提交 GitHub Issue
- 发送邮件至项目维护者

---

**享受 AI 驱动的编程体验！** 🚀
