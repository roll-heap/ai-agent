"""
raptor的核心思想：
将同一层的节点聚类，把每个聚类中的节点内容进行摘要，再将摘要作为新父节点，逐层向上构建树

Hugging Face:
    conda list sentence-transformers
    conda install sentence-transformers

添加环境变量
API_KEY=;BASE_URL=;MODE_NAME=
"""
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from openai import OpenAI
from sentence_transformers import SentenceTransformer

from common.utils import AgentUtils
from config import log


@dataclass
class TreeNode:
    """
    记住一个 Python 开发原则：
    - 不可变对象（如 str、int、tuple）：通常可以直接作为默认值。
    - 可变对象（如 list、dict、set）：作为 dataclass 字段默认值时，使用 default_factory。
    在@dataclass注解下，如果不给默认值就是必填，如果给了默认值不是必填，初始化时作为默认值
    """
    # 节点唯一标识 必填
    id: str
    # 叶子节点保存原始文本
    # 父节点保存聚类摘要
    text: str
    # 节点层级
    level: int = 0
    # 节点向量
    embedding: Optional[list[float]] = None
    # 子节点ID
    # children 声明为 list[str]，默认值却是 None，类型与默认值不一致。
    # 如果改成 children: list[str] = []，又会导致多个实例共享同一个列表
    # 应该使用 field(default_factory=list)，让每个实例创建自己的列表。
    children: list[str] = field(default_factory=list)
    # 父节点ID
    parent: Optional[str] = None
    # 节点摘要
    summary: Optional[str] = None

# 摘要生成器
class RaptorSummarizer:
    """
    RAPTOR摘要生成器
    复用项目现有的模型配置和LangChain ChatModel初始化方式
    """
    def __init__(self, nodes: dict[str, TreeNode]):
        # 创建 OpenAI SDK 客户端
        #
        # OpenAI SDK 会负责：
        # - API 请求
        # - HTTP 通信
        # - 响应解析
        # - API 异常处理
        #
        # base_url 为 None 时使用默认接口地址
        self.model_name=os.getenv("MODE_NAME")
        self.client = OpenAI(
            api_key=os.getenv("API_KEY"),
            base_url=os.getenv("BASE_URL"),
            timeout=60,
            max_retries=2
        )
        # 初始化 Embedding 模型，负责将文本转换为向量
        embedding_model_name = "sentence-transformers/all-MiniLM-L6-v2"
        cache_dir = AgentUtils.get_project_root(project_name="ai-agent") / "cache" / "hugging_face_cache" / embedding_model_name
        Path.mkdir(cache_dir, parents=True, exist_ok=True)
        self.embedding_model = SentenceTransformer(
            model_name_or_path = embedding_model_name,
            cache_folder=str(cache_dir),
            local_files_only=True # False：不加载本地模型， True：加载本地模型
        )
        # 保存所有树节点 key -> 节点ID value -> TreeNode对象
        self.nodes: dict[str, TreeNode] = nodes
        # 保存跟节点ID
        self.root_nodes: list[str] = []
        log.info(f"Raptor索引器初始化完成，模型：{self.model_name}")

    def summarize_text(self, text: str, max_length: int = 200) -> str:
        """
        使用大语言模型生成摘要
        Args:
            text:待摘要的文本
            max_length: 摘要最大单词数，这是Prompt中对模型的要求，并非严格的Token数限制
        Return: 模型生成的摘要文本
        """
        if not text or not text.strip():
            raise ValueError("待摘要文本不能为空")
        log.info(f"开始调用LLM生成摘要，输入字符数：{len(text)}")
        try:
            messages = [
                    {
                        "role": "system",
                        "content": (
                            "You are a helpful assistant that creates "
                            "concise summaries focusing on key technical "
                            "information."
                        )
                    },
                    {
                        "role": "user",
                        "content": (
                            f"Summarize the following text in "
                            f"{max_length} words or less, "
                            f"focusing on the main technical concepts "
                            f"and important details:\n\n"
                            f"{text}"
                        )
                    },
                ]
            response = self.client.chat.completions.create(# 指定模型
                model=self.model_name,
                # 提供对话消息
                messages=messages,
                max_tokens=max_length * 2,
                temperature=0.1
            )
            # 获取模型返回内容
            content = response.choices[0].message.content
            # 校验模型返回结果
            if content is None or not content.strip():
                raise ValueError("LLM返回了空摘要")
            summary = content.strip()
            log.info(f"LLM摘要生成成功，摘要字符数：{len(summary)}")
            return summary
        except Exception as e:
            log.exception("LLM摘要生成失败")
            # 当前实践选择明确抛出异常，避免调用失败后将原文截断内容误认为模型摘要
            raise RuntimeError(f"Raptor摘要生成失败") from e

    # 根据聚类结果分组节点
    def group_nodes(self, node_ids: list[str], cluster_labels: list[int]) -> dict[int, list[str]]:
        """
        根据聚类标签，将节点ID分组
        Args:node_ids:当前层所有节点ID
            cluster_labels：每个节点对应的聚类标签
        Return: 聚类ID->节点ID列表
        """
        if len(node_ids) != len(cluster_labels):
            raise ValueError("节点数量与聚类标签数量不一致")
        clusters: dict[int, list[str]] = {}
        # zip(node_ids, cluster_labels)是 Python 内置函数 zip() 的用法，作用是：将两个列表中相同位置的元素一一配对。
        # node_ids = [101, 102, 103, 104]
        # cluster_labels = [0, 1, 0, 2]
        # result = zip(node_ids, cluster_labels)
        # print(list(result)) -> [(101, 0), (102, 1), (103, 0), (104, 2)]
        for node_id, label in zip(node_ids, cluster_labels):
            # 检查节点是否存在
            if node_id not in self.nodes:
                raise KeyError(f"节点不存在：{node_id}")
            # 如果当前聚类还没有对应的列表，则初始化
            if label not in clusters:
                clusters[label] = []
            # 将节点ID放入对应的聚类
            clusters[label].append(node_id)
        return clusters

    # 合并同意聚类的节点文本
    def combine_cluster_text(self, child_ids:list[str]) -> str:
        """
        根据节点ID获取节点文本并合并
        Args: child_ids:当前聚类中的节点
        Returns: 合并后的文本
        """
        texts = []
        for child_id in child_ids:
            # 根据节点Id获取节点
            node = self.nodes.get(child_id)
            if node is None:
                raise KeyError(f"聚类中不存在的节点：{child_id}")
            texts.append(node.text)
        combine_text = "\n\n".join(texts)
        return combine_text

    # 遍历聚类并生成摘要
    def summarize_clusters(self, clusters:dict[int, list[str]], max_length: int) -> dict[int, str]:
        """
        对每个聚类生成摘要。
        处理流程：
        聚类
          ↓
        获取子节点
          ↓
        合并节点文本
          ↓
        调用 LLM
          ↓
        保存摘要结果
        Args: clusters:聚类结果。
              max_length: 摘要长度限制。
        Returns: 聚类 ID -> 摘要文本
        """
        summaries: dict[int, str] = {}
        for cluster_id, child_ids in clusters.items():
            log.info(f"开始处理聚类：{cluster_id}, 节点数量：{len(child_ids)}")
            # 1、合并当前聚类中所有子节点文本
            combine_cluster_text = self.combine_cluster_text(child_ids)
            summary = self.summarize_text(combine_cluster_text)
            summaries[cluster_id] = summary
            log.info(f"聚类：{cluster_id}生成摘要完成")
        return summaries

    def create_embedding(self, text: str) -> list[float]:
        """
        将一段文本转换为Embedding向量
        Args: text：需要转换的文本，当前传入聚类摘要
        Return: 一堆浮点数列表，表示文本的语义向量
        """
        if not text or not text.strip():
            raise ValueError("生成Embedding的文本不能为空")
        # encode接收文本列表，因此这里将单挑文本包装成列表，返回结果是二维数组，形状为（1，向量维度）
        embeddings = self.embedding_model.encode([text])
        # 取出第一条文本对应的向量，转换为普通 list，便于后续存储和使用
        embedding = embeddings[0].tolist()
        return embedding

    def create_parent_nodes(self, cluster: dict[int, list[str]], summaries: dict[int, str], current_level:int=1) -> list[str]:
        """
        根据聚类结果和聚类摘要创建父节点。
        Args:
            clusters:
                聚类结果，例如：
                {
                    0: ["A", "C", "E"],
                    1: ["B", "D"]
                }
            summaries:
                聚类摘要，例如：
                {
                    0: "Java 是一种面向对象的编程语言...",
                    1: "Python 是一种解释型编程语言..."
                }
            current_level:
                当前要创建的父节点层级。
        Returns:
            创建的父节点 ID 列表。
        """
        parent_ids = []
        for cluster_id, child_ids in cluster.items():
            summary = summaries[cluster_id]
            if not summary or summary is None:
                raise ValueError(f"聚类{cluster_id}的摘要不能为空")
            # 检查子节点是否存在
            if any(node_id not in self.nodes for node_id in child_ids):
                raise KeyError("非法的节点存在")
            # 将聚类摘要转换为Embedding
            summary_embedding = self.create_embedding(summary)
            # 生成父节点ID
            parent_id = f"level{current_level}_cluster{cluster_id}"
            if parent_id in self.nodes:
                raise ValueError(f"父节点{parent_id}已存在")
            # 创建父节点
            parent_node = TreeNode(
                id = parent_id,
                text=summary,
                summary=summary,
                level=current_level,
                embedding=summary_embedding,
                children=child_ids.copy(),
                parent=None
            )
            # 更新所有子节点的parent字段
            for child_id in child_ids:
                child_node = self.nodes[child_id]
                child_node.parent=parent_id
            # 将父节点保存到节点字典
            self.nodes[parent_id]=parent_node
            # 记录父节点ID
            parent_ids.append(parent_id)
        return parent_ids


def main():

    # --------------------------------------------------------
    # 创建叶子节点
    # --------------------------------------------------------
    nodes = {
        "A": TreeNode(
            id="A",
            text="Java 是一种面向对象的编程语言。"
        ),
        "B": TreeNode(
            id="B",
            text="Python 是一种解释型编程语言。"
        ),
        "C": TreeNode(
            id="C",
            text="Java 支持多线程并发编程。"
        ),
        "D": TreeNode(
            id="D",
            text="Python 支持多种编程范式。"
        ),
        "E": TreeNode(
            id="E",
            text="Java 拥有丰富的生态系统。"
        )
    }
    indexer = RaptorSummarizer(nodes)

    # --------------------------------------------------------
    # 4.4 模拟聚类结果
    # --------------------------------------------------------

    # 假设前面的 Embedding 聚类已经完成。
    #
    # 节点 ID：
    # A、B、C、D、E
    #
    # 聚类标签：
    # 0、1、0、1、0
    #
    # 聚类结果：
    # 聚类 0 -> A、C、E
    # 聚类 1 -> B、D
    node_ids = ["A", "B", "C", "D", "E"]
    cluster_labels = [0, 1, 0, 1, 0]
    # 根据聚类标签分组节点
    clusters = indexer.group_nodes(
        node_ids=node_ids,
        cluster_labels=cluster_labels
    )
    print("========== 聚类结果 ==========")
    for cluster_id, child_ids in clusters.items():
        print(
            f"聚类 {cluster_id}: {child_ids}"
        )
    # --------------------------------------------------------
    # 4.5 合并文本并调用真实 LLM
    # --------------------------------------------------------
    summaries = indexer.summarize_clusters(
        clusters=clusters,
        max_length=200
    )
    # --------------------------------------------------------
    # 4.6 查看摘要结果
    # --------------------------------------------------------
    print("\n========== 最终摘要结果 ==========")
    for cluster_id, summary in summaries.items():
        print(f"\n聚类 ID: {cluster_id}")
        print(f"摘要: {summary}")

    for cluster_id, summaries in summaries.items():
        embedding = indexer.create_embedding(summaries)
        print(f"聚类ID：{cluster_id}, 向量维度：{len(embedding)}, 向量前5个值：{embedding[0:5]}")

    parent_ids = indexer.create_parent_nodes(cluster=clusters, summaries=summaries, current_level=1)
    for parent_id in parent_ids:
        parent_node = indexer.nodes[parent_id]
        print(f"\n父节点 ID：{parent_node.id}")
        print(f"层级：{parent_node.level}")
        print(f"子节点：{parent_node.children}")
        print(f"Embedding 维度：{len(parent_node.embedding)}")
        for child_id in parent_node.children:
            child_node = indexer.nodes[child_id]

            print(
                f"子节点 {child_id} -> "
                f"父节点 {child_node.parent}"
            )


# ============================================================
# 五、程序入口
# ============================================================

if __name__ == "__main__":
    main()








