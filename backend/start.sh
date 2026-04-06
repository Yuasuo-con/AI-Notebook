#!/bin/bash
# 启动脚本

# 检查 Docker 是否运行
if ! docker ps > /dev/null 2>&1; then
    echo "错误: Docker 未运行，请先启动 Docker"
    exit 1
fi

# 检查环境变量文件
if [ ! -f .env ]; then
    echo "警告: .env 文件不存在，使用默认配置"
    if [ -f .env.example ]; then
        cp .env.example .env
        echo "已从 .env.example 创建 .env 文件，请根据需要修改"
    fi
fi

# 启动服务
echo "启动 Notebook Platform Backend..."
uvicorn main:app --reload --host 0.0.0.0 --port 8000

