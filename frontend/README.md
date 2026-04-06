# AI Notebook Frontend

基于 Next.js + TailwindCSS + Monaco Editor 的现代化 Notebook 前端界面。

## 🎯 功能特性

- ✅ **用户认证**：登录/注册，JWT token 管理
- ✅ **文件管理**：文件浏览、创建、编辑、删除
- ✅ **Notebook 管理**：创建和管理 Notebook 文件
- ✅ **代码执行**：支持 Python 代码执行，实时显示输出
- ✅ **Markdown 支持**：支持 Markdown 单元格，编辑/预览模式
- ✅ **会话管理**：自动创建和管理 Kernel 会话
- ✅ **响应式设计**：现代化的 UI，适配各种屏幕尺寸

## 📦 安装依赖

```bash
cd frontend
npm install
```

## 🚀 启动开发服务器

```bash
npm run dev
```

访问 http://localhost:3000

## 🔧 环境变量

创建 `.env.local` 文件：

```env
NEXT_PUBLIC_API_URL=http://localhost:8000
```

## 📁 项目结构

```
frontend/
├── app/
│   ├── layout.tsx          # 根布局（包含 AuthProvider）
│   ├── page.tsx            # 主页面（Notebook 界面）
│   ├── login/
│   │   └── page.tsx        # 登录/注册页面
│   └── globals.css         # 全局样式
├── components/
│   ├── NotebookCell.tsx    # Notebook 单元格组件
│   ├── AIAssistant.tsx     # AI 助手组件
│   ├── FileExplorer.tsx    # 文件管理器组件
│   └── FileViewer.tsx      # 文件查看器组件
├── contexts/
│   └── AuthContext.tsx     # 认证上下文
├── lib/
│   └── api.ts              # API 客户端
└── types/
    └── jupyter.ts           # Jupyter 类型定义
```

## 🔌 API 集成

前端通过 `lib/api.ts` 与后端通信：

- 自动处理 JWT token（从 cookie 或 localStorage）
- 统一的错误处理
- 类型安全的 API 调用

## 🎨 主要组件

### NotebookCell
- 支持 Markdown 和 Code 两种类型
- Monaco Editor 集成
- 代码执行和输出显示
- 类型切换功能

### AIAssistant
- AI 聊天助手
- 流式响应支持
- 会话管理

### FileExplorer
- 文件列表浏览
- 文件创建、删除、重命名
- 文件上传下载

### FileViewer
- 文件内容查看和编辑
- 支持多种文件类型

### AuthContext
- 用户认证状态管理
- 登录/注册/登出功能
- 自动检查认证状态

## 📝 使用流程

1. **注册/登录**：访问 `/login` 页面
2. **创建/打开 Notebook**：使用文件管理器创建或打开 `.ipynb` 文件
3. **创建单元格**：添加 Markdown 或 Code 单元格
4. **执行代码**：点击运行按钮执行 Python 代码
5. **查看输出**：实时查看执行结果
6. **使用 AI 助手**：在侧边栏与 AI 助手对话，获取代码解释和优化建议

## 🔐 认证流程

1. 用户登录后，token 存储在 HttpOnly cookie 中
2. 前端自动在请求中包含 token（通过 credentials: 'include'）
3. 如果 token 过期或无效，自动跳转到登录页

## 🐛 故障排除

### API 请求失败
- 检查后端服务是否运行
- 检查 `NEXT_PUBLIC_API_URL` 环境变量
- 检查浏览器控制台的错误信息

### 认证失败
- 检查 token 是否有效
- 清除 localStorage 和 cookies 后重新登录
- 检查后端 CORS 配置

### 代码执行失败
- 检查后端 Kernel 是否正常启动
- 查看浏览器控制台的错误信息
- 检查网络连接
