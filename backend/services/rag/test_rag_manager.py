"""
RAGManager 简单测试脚本

用法示例：
  python -m services.rag.test_rag_manager \
    --user-id 1 \
    --global-kb /home/cax/notebook_data/global_kb \
    --user-base /home/cax/notebook_data \
    --add-file /home/cax/notebook_data/sample.txt \
    --query "什么是快速排序？" \
    --notebook-id nb-1
"""

import os
import argparse
import textwrap
from typing import List

from .rag_manager import RAGManager


def ensure_sample_file(path: str):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if not os.path.exists(path):
        with open(path, "w", encoding="utf-8") as f:
            f.write(textwrap.dedent("""\
                快速排序是一种分治法排序算法。核心步骤：
                1) 选取基准元素（pivot）
                2) 分区（小于 pivot 的放左边，大于的放右边）
                3) 递归处理左右子数组
            """))


def main():
    parser = argparse.ArgumentParser("RAGManager test")
    parser.add_argument("--user-id", type=int, default=1, help="测试用户ID")
    parser.add_argument("--notebook-id", type=str, default="", help="可选：笔记本ID")
    parser.add_argument("--global-kb", type=str, default="/home/cax/notebook_data/global_kb", help="全局KB路径")
    parser.add_argument("--user-base", type=str, default="/home/cax/notebook_data", help="用户数据基础路径")
    parser.add_argument("--add-file", type=str, default="", help="添加到用户KB或全局KB的文件路径")
    parser.add_argument("--to-global", action="store_true", help="将文件添加到全局KB（默认添加到用户KB）")
    parser.add_argument("--query", type=str, default="介绍一下快速排序", help="测试查询")
    parser.add_argument("--embed-cells", action="store_true", help="是否测试笔记本临时上下文嵌入")
    args = parser.parse_args()

    # 初始化 RAGManager
    rag = RAGManager(
        global_kb_path=args.global_kb,
        user_base_path=args.user_base
    )

    # 准备测试文件
    if not args.add_file:
        default_file = os.path.join(args.user_base, "sample.txt")
        ensure_sample_file(default_file)
        args.add_file = default_file

    # 添加文件
    if args.to_global:
        print(f"[TEST] 添加到全局KB: {args.add_file}")
        ids = rag.add_to_global_kb(args.add_file)
        print(f"[OK] 全局KB 文档块数: {len(ids)}")
    else:
        print(f"[TEST] 添加到用户KB(user={args.user_id}): {args.add_file}")
        ids = rag.add_to_user_kb(args.user_id, args.add_file)
        print(f"[OK] 用户KB 文档块数: {len(ids)}")

    # 可选：笔记本临时上下文
    if args.embed_cells and args.notebook_id:
        cells: List[str] = [
            "def quicksort(arr):\n    if len(arr) <= 1:\n        return arr\n    pivot = arr[len(arr)//2]\n    left = [x for x in arr if x < pivot]\n    middle = [x for x in arr if x == pivot]\n    right = [x for x in arr if x > pivot]\n    return quicksort(left) + middle + quicksort(right)",
            "# 这是一个关于快速排序的代码实现与说明"
        ]
        print(f"[TEST] 嵌入笔记本上下文(user={args.user_id}, notebook={args.notebook_id})")
        nb_ids = rag.embed_notebook_temp_context(args.user_id, args.notebook_id, cells)
        print(f"[OK] 笔记本KB 文档块数: {len(nb_ids)}")

    # 搜索
    print(f"[TEST] 搜索: {args.query}")
    docs = rag.search(
        user_id=args.user_id,
        query=args.query,
        notebook_id=args.notebook_id or None,
        k=4
    )
    print(f"[OK] 命中文档数: {len(docs)}")
    for i, d in enumerate(docs, 1):
        snippet = d.page_content[:200].replace("\n", " ")
        print(f"  [{i}] {snippet} ...")


if __name__ == "__main__":
    main()


