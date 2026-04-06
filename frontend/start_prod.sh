#!/bin/bash
# 前端生产环境启动脚本

# 检查 Node.js
if ! command -v node &> /dev/null; then
    echo "错误: Node.js 未安装"
    exit 1
fi

# 检查环境变量
if [ ! -f .env.production ]; then
    echo "警告: .env.production 文件不存在"
    if [ -f .env.local ]; then
        echo "使用 .env.local 作为生产环境配置"
        export $(cat .env.local | grep -v '^#' | xargs)
    else
        echo "警告: 未找到环境变量文件，使用默认配置"
        echo "建议创建 .env.production 文件并设置 NEXT_PUBLIC_API_URL"
    fi
fi

# 检查是否已构建
if [ ! -d ".next" ]; then
    echo "未找到构建文件，开始构建..."
    npm run build
    if [ $? -ne 0 ]; then
        echo "构建失败，请检查错误信息"
        exit 1
    fi
fi

echo "启动 Notebook Platform Frontend (生产模式)..."
echo "访问地址: http://localhost:3000"
echo ""
echo "按 Ctrl+C 停止服务"
echo ""

# 启动生产服务器
npm start

