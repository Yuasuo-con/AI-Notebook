#!/bin/bash
# 容器启动脚本

echo "启动 Notebook Container Service..."
echo "User ID: ${USER_ID}"
echo "Work Directory: /home/notebook"

# 确保工作目录存在
mkdir -p /home/notebook
chmod 777 /home/notebook

# 如果工作目录为空，复制初始文件（使用手册和示例文件）
if [ -z "$(ls -A /home/notebook)" ]; then
    echo "工作目录为空，正在复制初始文件..."
    
    # 复制使用手册
    if [ -f /app/00_使用手册.ipynb ]; then
        cp /app/00_使用手册.ipynb /home/notebook/
        echo "✅ 已复制使用手册: 00_使用手册.ipynb"
    else
        echo "⚠️  使用手册不存在，跳过"
    fi
    
    # 复制 MLP 训练示例文件
    if [ -f /app/01_example_mlp_training.ipynb ]; then
        cp /app/01_example_mlp_training.ipynb /home/notebook/
        echo "✅ 已复制示例文件: 01_example_mlp_training.ipynb"
    else
        echo "⚠️  MLP 训练示例文件不存在，跳过"
    fi
    
    # 复制图片分类示例文件
    if [ -f /app/02_image_classification.ipynb ]; then
        cp /app/02_image_classification.ipynb /home/notebook/
        echo "✅ 已复制示例文件: 02_image_classification.ipynb"
    else
        echo "⚠️  图片分类示例文件不存在，跳过"
    fi
else
    echo "工作目录已有文件，跳过初始文件复制"
fi

# 启动 FastAPI 应用
exec uvicorn app:app --host 0.0.0.0 --port 8888 --log-level info

