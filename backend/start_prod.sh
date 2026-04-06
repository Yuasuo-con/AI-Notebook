#!/bin/bash
# 生产环境启动脚本

# 激活虚拟环境
# 检查项目根目录的虚拟环境
if [ -d "../venv" ]; then
    source ../venv/bin/activate
elif [ -d "venv" ]; then
    source venv/bin/activate
else
    echo "错误: 虚拟环境不存在"
    echo "请创建虚拟环境:"
    echo "  在项目根目录: python3 -m venv venv"
    echo "  或在 backend 目录: python3 -m venv venv"
    exit 1
fi

# 检查 Docker
if ! docker ps > /dev/null 2>&1; then
    echo "错误: Docker 未运行，请先启动 Docker"
    exit 1
fi

# 检查环境变量文件
if [ ! -f .env ]; then
    echo "警告: .env 文件不存在"
    if [ -f .env.example ]; then
        echo "从 .env.example 创建 .env 文件..."
        cp .env.example .env
        echo "请编辑 .env 文件并设置正确的配置，特别是 SECRET_KEY"
        exit 1
    else
        echo "错误: .env.example 文件不存在"
        exit 1
    fi
fi

# 检查是否安装了 gunicorn
if ! command -v gunicorn &> /dev/null; then
    echo "安装 gunicorn..."
    pip install gunicorn
fi

echo "启动 Notebook Platform Backend (生产模式)..."
echo "使用 gunicorn + uvicorn workers"
echo "访问地址: http://0.0.0.0:8000"
echo "API 文档: http://0.0.0.0:8000/docs"
echo ""
echo "按 Ctrl+C 停止服务"
echo ""

# 使用 gunicorn 运行（推荐生产环境）
gunicorn main:app \
    --workers 4 \
    --worker-class uvicorn.workers.UvicornWorker \
    --bind 0.0.0.0:8000 \
    --timeout 120 \
    --access-logfile - \
    --error-logfile - \
    --log-level info

# 如果不想使用 gunicorn，可以使用以下命令（性能较低）
# uvicorn main:app --host 0.0.0.0 --port 8000 --workers 4

