"""
验证项	                    验证方式
PDF 导入	        导入 PDF，检查任务结果，再检索其中的特征内容
Word 导入	    导入 DOCX，检查任务结果，再检索其中的特征内容
多文档批量导入	逐个提交文件，等待导入完成，再跨文档检索
Query Planner	创建有上下文的 Session，调用 search()
对照实验	        相同问题分别调用 find() 和 search()，比较返回结果
"""
import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

from openviking_sdk import SyncHTTPClient
from openviking_sdk.errors import NotFoundError

from test import SERVER_URL

SERVER_URL='http://127.0.0.1:1933'
RESOURCE_ROOT='viking://resources/document_tests/'
# 当前实践中的严重pdf和word
SUPPORTED_EXTENSIONS={
    '.pdf','.doc','.docx','.docm','.odt','.rtf'
}

def print_json(title:str, data:Any) -> None:
    """
    格式化输出接口返回结果
    :param title:
    :param data:
    :return:
    """
    print(f'\n{'='*20} {title} {'='*20}')
    print(json.dumps(data, ensure_ascii=False, indent=2, default=str))

def collect_files(paths: list[str]) -> list[Path]:
    """
    手机待带入文件，支持传入文件或目录
    :param paths:
    :return:
    """
    files:list[Path] = []
    for item in paths:
        path = Path(item).expanduser().resolve()
        if not path.exists():
            print(f'[跳过]路径不存在：{path}')
            continue
        if path.is_file():
            if path.suffix.lower() in SUPPORTED_EXTENSIONS:
                files.append(path)
            else:
                print(f'[跳过]不支持的文件类型：{path}')
            continue
        if path.is_dir():
            for file_path in path.rglob('*'):
                if file_path.is_file() and file_path.suffix.lower() in SUPPORTED_EXTENSIONS:
                    files.append(file_path)
    # 去重并保持顺序
    return list(dict.fromkeys(files))


def import_document(client:SyncHTTPClient, files: list[Path]) -> list[dict[str, Any]]:
    """
    逐个导入文档，等待每个导入任务完成
    :param client:
    :param files:
    :return:
    """
    imported: list[dict[str, Any]] = []
    print('\n开始导入文档')
    for index, file_path in enumerate(files, start=1):
        print(f"\n[{index}/{len(files)}] 正在导入：{file_path.name}")
        try:
            result = client.add_resource(path=str(file_path), parent=RESOURCE_ROOT, wait=True, timeout=600)
            print_json(f'{file_path.name}导入结果', result)
            imported.append({
                "file": str(file_path),
                "name": file_path.name,
                "result":result,
                "success": True
            })
        except Exception as e:
            print(f"[导入失败] {file_path.name}: {e}")
            imported.append({
                "file": str(file_path),
                "name": file_path.name,
                "error": str(e),
                "success": False,
            })
    return imported

def run_find(client: SyncHTTPClient, query: str) -> dict[str, Any] | None:
    """
    执行无Session上下文的find检索
    :param clent:
    :param query:
    :return:
    """
    print('\n开始执行find()')
    try:
        result = client.find(query=query, target_uri=RESOURCE_ROOT, limit=10)
        print_json("find() 返回结果", result)
        return result
    except Exception as exc:
        print(f"[find 失败] {exc}")
        return None

def run_search(client:SyncHTTPClient, query:str) -> dict[str, Any]:
    """
    创建上下文的Session再执行search检索
    :param client:
    :param query:
    :return:
    """
    try:
        # 创建会话
        session_info = client.create_session()
        print_json("Session 创建结果", session_info)
        session_id = session_info.get("session_id")
        if not session_id:
            raise RuntimeError(f"创建 Session 后没有获得 session_id：{session_info}")
        # 写入对话上下文，为意图分析提供背景
        message_result = client.add_message(
            session_id=session_id,
            role="user",
            content=(
                "我们正在分析一个软件项目的技术文档。"
                "重点关注系统架构、登录认证、数据库设计，"
                "以及这些模块之间的关系。"
            ),
        )
        print_json("Session 消息写入结果", message_result)
        # 执行带 Session 上下文的检索
        result = client.search(
            query=query,
            session_id=session_id,
            target_uri=RESOURCE_ROOT,
            limit=10,
        )
        print_json("search() 返回结果", result)
        return result
    except Exception as exc:
        print(f"[search 失败] {exc}")
        return None

def main():
    parser = argparse.ArgumentParser(
        description="OpenViking PDF、Word、多文档及 Query Planner 验证"
    )
    parser.add_argument(
        'paths',
        nargs='*',
        default=['./test_docs'],
        help='待导入文件或目录，默认 ./test_docs'
    )
    parser.add_argument(
        "--query",
        default="项目的登录认证方案是什么？需要关注哪些安全设计？",
        help="检索问题",
    )
    args = parser.parse_args()
    # 第一步：收集文件
    files = collect_files(args.paths)
    if not files:
        print("没有找到支持的 PDF 或 Word 文档。")
        sys.exit(1)
    print("待导入文档：")
    for file_path in files:
        print(f" - {file_path}")

    # 第二步：连接 OpenViking
    client = SyncHTTPClient(url=SERVER_URL)
    client.initialize()
    print("openviking连接成功")

    try:
        client.ls(uri=RESOURCE_ROOT)
        print(f"资源目录已存在，不创建：{RESOURCE_ROOT}")
    except NotFoundError as e:
        client.mkdir(uri=RESOURCE_ROOT)
        print(f"资源目录创建成功:{RESOURCE_ROOT}")

    # 第三步：逐个导入文档
    imported = import_document(client, files)
    successful = [item for item in imported if item["success"]]

    failed = [item for item in imported if not item["success"]]

    print(f"\n导入统计 \n文档总数：{len(files)} \n提交成功：{len(successful)} \n提交失败：{len(failed)}")
    if not successful:
        print("没有成功导入的文档，停止检索。")
        sys.exit(1)

    # 第四步：等待资源处理和索引任务稳定
    # add_resource(wait=True) 已请求等待导入任务完成。
    # 这里短暂等待，避免立即检索时索引尚未可见。
    time.sleep(2)

    # 第五步：执行 find 检索
    find_result = run_find(client, args.query,)

    # 第六步：执行 search 检索
    search_result = run_search(client, args.query,)

    # 第七步：输出本次验证摘要
    print("\n" + "=" * 60)
    print("验证摘要")
    print("=" * 60)

    print(f"文档总数：{len(files)} \n导入成功：{len(successful)} \n导入失败：{len(failed)}")
    print(f"find() 是否返回：{find_result is not None}")
    print(f"search() 是否返回：{search_result is not None}")

    print("\n注意：接口正常返回不等于 PDF/Word 已完整解析，也不等于 Query Planner 已经触发。")
    print("需要结合检索命中内容、search 返回结构和服务端日志判断最终验证结果。")

if __name__ == "__main__":
    main()
