FROM pytorch/pytorch:2.9.0-cuda12.6-cudnn9-runtime

# 设置工作目录
WORKDIR /app

# 安装系统依赖（包括中文字体）
RUN apt-get update && apt-get install -y \
    python3-pip \
    git \
    curl \
    libgl1-mesa-glx \
    libglib2.0-0 \
    libsm6 \
    libxext6 \
    libxrender-dev \
    libgomp1 \
    fonts-wqy-zenhei \
    fonts-wqy-microhei \
    fonts-noto-cjk \
    && rm -rf /var/lib/apt/lists/*

# 安装 Python 依赖
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 安装 Jupyter Kernel
RUN pip install --no-cache-dir \
    ipykernel \
    jupyter-client \
    ipython

# 创建用户工作目录
RUN mkdir -p /home/notebook && chmod 777 /home/notebook

# 复制应用代码
COPY app.py .
COPY start.sh .
# 复制初始文件（使用手册和示例文件）
COPY 00_使用手册.ipynb .
COPY 01_example_mlp_training.ipynb .
COPY 02_image_classification.ipynb .

# 设置启动脚本可执行
RUN chmod +x start.sh

# 暴露端口（后端会映射随机端口）
EXPOSE 8888

# 启动应用
CMD ["./start.sh"]

