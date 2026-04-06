# Notebook Container Service

容器内服务，提供代码执行和文件管理功能。

## 功能

- **代码执行**: 使用 IPython Kernel 执行 Python 代码
- **文件管理**: 提供完整的文件 CRUD 操作
- **认证**: 基于 Bearer Token 的认证机制

## 预装库

### 深度学习框架
- PyTorch 2.9.0 (CUDA 12.6, cuDNN 9) - 基础镜像自带

### 数据处理
- NumPy, Pandas, SciPy

### 数据可视化
- Matplotlib - 基础绘图
- Seaborn - 统计绘图
- Plotly - 交互式图表
- Bokeh - 交互式可视化

### 图像处理
- Pillow (PIL) - 图像处理
- OpenCV - 计算机视觉
- scikit-image - 图像处理算法
- imageio - 图像 I/O

### 深度学习可视化工具
- TensorBoard - 训练可视化
- Weights & Biases (wandb) - 实验跟踪

### 其他工具
- tqdm - 进度条
- rich - 终端美化

## 构建镜像

```bash
cd container
docker build -t notebook-agent:latest .
```

## 运行容器

```bash
# 创建 Volume
docker volume create user_1_vol

# 运行容器
docker run -d \
  --name notebook_user_1 \
  -p 12345:8888 \
  -v user_1_vol:/home/notebook \
  -e AUTH_TOKEN=your-secret-token-here \
  -e USER_ID=1 \
  notebook-agent:latest
```

## 测试

```bash
# 健康检查
curl http://localhost:12345/health

# 执行代码
curl -X POST "http://localhost:12345/kernel/execute" \
  -H "Authorization: Bearer your-secret-token-here" \
  -H "Content-Type: application/json" \
  -d '{"code": "print(123)"}'

# 列出文件
curl -X GET "http://localhost:12345/fs/list?path=" \
  -H "Authorization: Bearer your-secret-token-here"
```

## API 文档

详细的 API 规范请参考 `../backend_new/CONTAINER_API.md`。

## 环境变量

- `AUTH_TOKEN`: 认证 token（必需）
- `USER_ID`: 用户 ID（可选，用于日志）

## 工作目录

所有文件操作都在 `/home/notebook` 目录下进行，这是 Docker Volume 的挂载点。

