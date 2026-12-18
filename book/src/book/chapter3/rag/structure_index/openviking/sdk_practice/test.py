# openViking Server地址
import time
from importlib.metadata import version
from pathlib import Path

from openviking_sdk import SyncHTTPClient

SERVER_URL = 'http://127.0.0.1:1933'
# 本次实践使用的知识库目录
RESOURCE_PARENT = 'viking://resources/'

def wait_for_task(client, task_id:str, timeout:int=300):
    """
    等等资源导入任务完成
    :param client:
    :param task_id: 仅表示任务已提交，必须等到completed才能确认处理完成
    :param timeout:
    :return:
    """
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        task = client.get_task(task_id=task_id)
        if task is None:
            raise RuntimeError(f"任务不存在:{task_id}")
        status = task.get('status')
        print(f"资源处理状态：{status}")
        if status == 'completed':
            return task
        if status in {"failed", "cancelled"}:
            raise RuntimeError(f"资源导入是不：{task}")
        time.sleep(2)
    raise TimeoutError(f"等待资源处理超时：{task_id}")

def create_sample_file() -> Path:
    """
    场景本次实践使用的Markdown知识文件
    :return:
    """
    file_path = Path(__file__).with_name("openviking_sdk_sample.md")
    content = """# OpenViking 文件系统知识

    OpenViking 使用 viking:// URI 定位知识资源。

    ## L0 摘要

    L0 用于快速描述一个知识目录的主要内容，
    帮助 Agent 判断当前目录是否与用户问题相关。

    ## L1 概览

    L1 用于描述目录下的知识文件及其主要内容，
    帮助 Agent 定位需要读取的具体文件。

    ## L2 正文

    L2 保存知识文件的完整正文。
    当 Agent 确定需要某个知识文件时，再读取 L2 内容。

    ## 向量检索

    Embedding 模型负责将文本转换成向量，
    OpenViking 使用向量检索查找与查询相关的知识。
    """

    file_path.write_text(content, encoding="utf-8")
    return file_path

def main():
    print(f"SDK 版本：{version('openviking-sdk')}")
    client = SyncHTTPClient(url=SERVER_URL)
    initialized = False
    try:
        # 1. 初始化 SDK 客户端
        client.initialize()
        initialized = True
        print("\nSDK 连接成功")
        # 2. 创建本地测试文件
        sample_file = create_sample_file()
        print(f"\n测试文件：{sample_file}")
        # 3. 将本地文件添加到 OpenViking
        submitted = client.add_resource(
            path=str(sample_file.resolve()),
            parent=RESOURCE_PARENT,
        )
        task_id = submitted.get("task_id")
        root_uri = submitted.get("root_uri")
        print(f"\n任务 ID：{task_id}")
        print(f"资源 URI：{root_uri}")
        if not root_uri:
            raise RuntimeError(f"没有获取到资源 URI：{submitted}")
        # 4. 等待后台导入、语义处理和向量化完成
        if task_id:
            task = wait_for_task(client, task_id)
            # 兼容从任务结果中获取最终 URI
            task_result = task.get("result") or {}
            root_uri = (
                task_result.get("root_uri")
                or task.get("resource_id")
                or root_uri
            )
        print("\n资源处理完成")
        # 5. 查看资源元信息
        root_info = client.stat(uri=root_uri)
        print("\n资源元信息：")
        print(root_info)
        # 6. 浏览资源目录
        if root_info.get("isDir"):
            entries = client.ls(uri=root_uri)
            print("\n目录内容：")
            for entry in entries:
                node_type = ("目录" if entry.get("isDir") else "文件")
                print(f"{node_type}：{entry.get('name')} {entry.get('uri')}")
            # 7. 读取 L0 摘要
            abstract = client.abstract(uri=root_uri)
            print("\n========== L0 摘要 ==========")
            print(abstract)
            # 8. 读取 L1 概览
            overview = client.overview(uri=root_uri)
            print("\n========== L1 概览 ==========")
            print(overview)
            # 查找目录下的实际知识文件
            files = [entry for entry in entries if not entry.get("isDir") and entry.get("uri")]
            # 如果直接子节点没有文件，则递归查找
            if not files:
                tree = client.tree(uri=root_uri)
                files = [
                    entry for entry in tree
                    if not entry.get("isDir")
                    and entry.get("uri")
                ]
            if not files:
                raise RuntimeError("资源目录下没有找到知识文件")
            file_uri = files[0]["uri"]
        else:
            # 如果导入结果本身就是文件 URI
            file_uri = root_uri
        # 9. 读取 L2 正文
        content = client.read(uri=file_uri)
        print("\n========== L2 正文 ==========")
        print(content)
        # 10. 执行语义检索
        results = client.find(
            query="OpenViking 的 L0、L1、L2 分别有什么作用？",
            target_uri=root_uri,
            limit=5,
        )
        print("\n========== 语义检索结果 ==========")
        resources = results.get("resources", [])
        for item in resources:
            print(f"URI：{item.get('uri')}")
            print(f"Score：{item.get('score')}")
            print(f"摘要：{item.get('abstract', '')}")
            print("-" * 40)
        print("\nSDK 实践流程执行结束")
    finally:
        # 确保释放 HTTP 客户端资源
        if initialized:
            client.close()

if __name__=='__main__':
    main()


