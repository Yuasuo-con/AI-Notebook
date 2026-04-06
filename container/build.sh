#!/bin/bash
# 构建 Docker 镜像脚本

echo "构建 Notebook Container 镜像..."

cd "$(dirname "$0")"

# 构建镜像
docker build -t notebook-agent:latest .

if [ $? -eq 0 ]; then
    echo "✅ 镜像构建成功: notebook-agent:latest"
    echo ""
    echo "可以使用以下命令测试容器："
    echo "  docker run -d --name notebook_test -p 12345:8888 -v test_vol:/home/notebook -e USER_ID=1 notebook-agent:latest"
    echo ""
    echo "或者让后端自动创建容器（用户登录时会自动创建）"
else
    echo "❌ 镜像构建失败"
    exit 1
fi

