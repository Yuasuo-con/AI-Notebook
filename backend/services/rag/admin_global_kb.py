"""
全局知识库（Global KB）管理员脚本

用法示例：
  # 查看帮助
  python -m services.rag.admin_global_kb -h

  # 查看当前全局库信息与文档统计
  python -m services.rag.admin_global_kb info

  # 向全局KB添加单个文件
  python -m services.rag.admin_global_kb add-file --path /home/cax/notebook_data/global_kb/intro.md

  # 递归添加目录中的文件（按后缀过滤）
  python -m services.rag.admin_global_kb add-dir --dir /home/cax/notebook_data/global_kb/docs --ext .txt,.md,.py,.ipynb,.pdf

  # 搜索
  python -m services.rag.admin_global_kb search --query "快速排序原理" --k 5

  # 清空全局KB（危险操作）
  python -m services.rag.admin_global_kb clear
"""

import argparse
import os
from typing import List

from .rag_manager import RAGManager
from .file_loader import FileLoader
from .vector_store_global import GlobalVectorStore
from config.settings import BIND_MOUNT_BASE


def get_global_store(explicit_path: str | None) -> GlobalVectorStore:
    base = explicit_path or os.path.join(BIND_MOUNT_BASE, "global_kb")
    persist = os.path.join(base, "vectors")
    return GlobalVectorStore(persist_directory=persist)


def cmd_info(args: argparse.Namespace):
    store = get_global_store(args.global_kb)
    path = store.persist_directory
    count = 0
    try:
        # 尝试获取底层 collection 计数（不同版本API可能不同）
        if hasattr(store, "vector_store") and store.vector_store is not None:
            vs = store.vector_store
            coll = getattr(vs, "_collection", None)
            if coll is not None and hasattr(coll, "count"):
                count = coll.count()
    except Exception:
        pass
    print(f"[GlobalKB]\n- persist_dir: {path}\n- doc_chunks: {count}")


def iter_files_from_dir(root_dir: str, exts: List[str]):
    exts_norm = {e.lower().strip() for e in exts if e}
    for r, _dirs, files in os.walk(root_dir):
        for fn in files:
            fpath = os.path.join(r, fn)
            ext = os.path.splitext(fn)[1].lower()
            if not exts_norm or ext in exts_norm:
                yield fpath


def cmd_add_file(args: argparse.Namespace):
    store = get_global_store(args.global_kb)
    path = args.path
    if not os.path.isfile(path):
        print(f"[ERR] 文件不存在: {path}")
        return
    try:
        ids = store.add_file(path)
        print(f"[OK] 已加入全局KB：{path}  块数={len(ids)}")
    except Exception as e:
        print(f"[ERR] 加入失败: {e}")


def cmd_add_dir(args: argparse.Namespace):
    store = get_global_store(args.global_kb)
    root = args.dir
    if not os.path.isdir(root):
        print(f"[ERR] 目录不存在: {root}")
        return
    exts = [e.strip() for e in (args.ext or ".txt,.md,.pdf,.py,.ipynb").split(",")]
    total_files = 0
    total_chunks = 0
    for f in iter_files_from_dir(root, exts):
        try:
            ids = store.add_file(f)
            total_files += 1
            total_chunks += len(ids)
            print(f"[ADD] {f}  chunks={len(ids)}")
        except Exception as e:
            print(f"[SKIP] {f}  err={e}")
    print(f"[DONE] files={total_files}  chunks={total_chunks}")


def cmd_search(args: argparse.Namespace):
    # 使用 RAGManager 以便保持与线上一致的检索配置（权重等）
    rag = RAGManager(
        global_kb_path=args.global_kb or os.path.join(BIND_MOUNT_BASE, "global_kb"),
        user_base_path=BIND_MOUNT_BASE,
    )
    # 管理员搜索只查全局库，可传 user_id=0/任意
    docs = rag.search(user_id=0, query=args.query, notebook_id=None, k=args.k)
    print(f"[RESULT] matched={len(docs)}")
    for i, d in enumerate(docs, 1):
        txt = (d.page_content or "").replace("\n", " ")
        print(f"  [{i}] {txt[:200]}{'...' if len(txt)>200 else ''}")


def cmd_clear(args: argparse.Namespace):
    store = get_global_store(args.global_kb)
    confirm = "y" if args.yes else input("确定清空全局KB？该操作不可恢复！(y/N): ").strip().lower()
    if confirm != "y":
        print("已取消。")
        return
    try:
        store.delete_collection()
        # 重新创建空集合
        store._load_or_create_store()
        print("[OK] 全局KB已清空并重建。")
    except Exception as e:
        print(f"[ERR] 清空失败: {e}")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser("GlobalKB Admin")
    p.add_argument("--global-kb", type=str, default=None, help="全局KB根目录（默认：BIND_MOUNT_BASE/global_kb）")

    sub = p.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser("info", help="查看全局KB信息")
    sp.set_defaults(func=cmd_info)

    sp = sub.add_parser("add-file", help="添加单个文件到全局KB")
    sp.add_argument("--path", type=str, required=True, help="文件路径")
    sp.set_defaults(func=cmd_add_file)

    sp = sub.add_parser("add-dir", help="递归添加目录下文件到全局KB")
    sp.add_argument("--dir", type=str, required=True, help="目录路径")
    sp.add_argument("--ext", type=str, default=".txt,.md,.pdf,.py,.ipynb", help="逗号分隔的扩展名白名单")
    sp.set_defaults(func=cmd_add_dir)

    sp = sub.add_parser("search", help="检索全局KB")
    sp.add_argument("--query", type=str, required=True, help="查询文本")
    sp.add_argument("--k", type=int, default=5, help="返回条数")
    sp.set_defaults(func=cmd_search)

    sp = sub.add_parser("clear", help="清空全局KB（危险）")
    sp.add_argument("-y", "--yes", action="store_true", help="不提示直接清空")
    sp.set_defaults(func=cmd_clear)

    return p


def main():
    parser = build_parser()
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()


