"""
raptor的核心思想：
将同一层的节点聚类，把每个聚类中的节点内容进行摘要，再将摘要作为新父节点，逐层向上构建树

Hugging Face:
    conda list sentence-transformers
    conda install sentence-transformers

添加环境变量
API_KEY=;BASE_URL=;MODE_NAME=
"""
import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import math

import numpy as np
from openai import OpenAI
from sentence_transformers import SentenceTransformer
from sklearn.mixture import GaussianMixture

from server.common import AgentUtils
from server.config import log
from sklearn.decomposition import PCA
# UMAP：优先使用的非线性降维算法 如果没有安装，后续会自动使用 PCA
try:
    import umap
except ImportError:
    umap = None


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
    def _group_nodes(self, node_ids: list[str], cluster_labels: list[int]) -> dict[int, list[str]]:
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
    def _combine_cluster_text(self, child_ids:list[str]) -> str:
        """
        根据节点ID获取节点文本并合并
        Args: child_ids:当前聚类中的节点
        Returns: 合并后的文本
        """
        texts = [self.nodes.get(child_id).text for child_id in child_ids if self.nodes.get(child_id) is not None and self.nodes.get(child_id).text is not None]
        combine_text = "\n\n".join(texts)
        return combine_text

    # 遍历聚类并生成摘要
    def _summarize_clusters(self, clusters:dict[int, list[str]]) -> dict[int, str]:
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
            combine_cluster_text = self._combine_cluster_text(child_ids)
            summary = self.summarize_text(combine_cluster_text)
            summaries[cluster_id] = summary
            log.info(f"聚类：{cluster_id} 生成摘要完成")
        return summaries

    def _create_embedding(self, text: str) -> list[float]:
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

    def _create_parent_nodes(self, clusters: dict[int, list[str]], summaries: dict[int, str], current_level:int=1) -> list[str]:
        """
        根据聚类结果和聚类摘要创建父节点。
        Args:clusters:聚类结果，例如：
                {
                    0: ["A", "C", "E"],
                    1: ["B", "D"]
                }
            summaries:聚类摘要，例如：
                {
                    0: "Java 是一种面向对象的编程语言...",
                    1: "Python 是一种解释型编程语言..."
                }
            current_level:当前要创建的父节点层级。
        Returns:创建的父节点 ID 列表。
        """
        parent_ids = []
        for cluster_id, child_ids in clusters.items():
            summary = summaries[cluster_id]
            if not summary or summary is None:
                raise ValueError(f"聚类{cluster_id}的摘要不能为空")
            # 检查子节点是否存在
            if any(node_id not in self.nodes for node_id in child_ids):
                raise KeyError("非法的节点存在")
            # 将聚类摘要转换为Embedding
            summary_embedding = self._create_embedding(summary)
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

    def _ensure_embeddings(self,node_ids):
        """
        确保当前层所有节点都有Embedding
        Args: node_ids:当前层参与聚类的节点ID列表
        Return：numpy.ndarry:节点Embedding矩阵 shap=(节点数量，embedding维度)
        处理逻辑：
            1、根据节点Id回去TreeNode
            2、如果节点没有Embedding，则使用节点文本生成
            3、搜集所有节点的Embedding，组成矩阵
        注意：Raptor第一层通常是叶子节点，可能没有预先生成Embedding，后续层的父节点在创建时已经生成了Embedding
            因此不需要重复计算
        """
        for node_id in node_ids:
            node = self.nodes[node_id]
            if node.embedding is None:
                node.embedding = self._create_embedding(node.text)
        # 将多个节点的向量转换为二维矩阵，供 GMM 使用
        return np.array([self.nodes[node_id].embedding for node_id in node_ids])

    def _cluster_nodes(self, embeddings, min_cluster=2, max_cluster=10):
        """
        使用 Gaussian Mixture Model 对节点 Embedding 进行聚类。
        参数：embeddings：节点Embedding矩阵
             min_clusters：最少聚类数量，默认2
             max_clusters：最多聚类数量，默认10
        返回：cluster_labels：每个节点对应的聚类标签
        处理逻辑：
            1、根据样本数量计算聚类数量
            2、如果embedding维度大于50，则执行降纬
            3、优先使用UMAP；UMAP不可用时使用PCA
            4、使用GMM训练模型并预测聚类标签
        注意：聚类标签只是分组表示，不代表raptor树的层级
        """
        n_samples = len(embeddings)
        if n_samples < 2:
            return np.zeros(n_samples, dtype=int)
        # 每5格样本大致对应一个聚类，且限制在min_cluster和max_cluster之间
        n_clusters = min(max(min_cluster, n_samples // 5), min(max_cluster, n_samples))
        embeddings_reduced = embeddings
        # 当embedding维度超过50时才执行降纬
        if embeddings.shape[1] > 50:
            if umap is not None and n_samples > 2:
                # 优先使用UMAP降纬到50维，n_neighbors不能大于样本数减1，且必须大于1
                # UMAP 要求 n_neighbors >= 2，即样本数至少为 3。当样本数为 2 时，条件 n_samples > 2 不满足，会走 PCA 分支，PCA 对样本数没有这个限制
                reducer = umap.UMAP(n_components=50, n_neighbors=min(15, n_samples - 1))
                embeddings_reduced = reducer.fit_transform(embeddings)
            else:
                # UMAP不可用，使用PCA降纬，降纬后的维度不能超过样本数减1或原始向量维度
                n_components=max(1, min(50, n_samples - 1, embeddings.shape[1]))
                reducer = PCA(n_components = n_components)
                embeddings_reduced = reducer.fit_transform(embeddings)

        # 创建GMM模型 random_state 固定随机种子
        model = GaussianMixture(n_components=n_clusters, random_state=42)
        # 根据embedding进行聚类，返回每个节点的聚类标签
        cluster_labels = model.fit_predict(embeddings_reduced)
        return cluster_labels


    def build_tree(self, current_level_ids, cluster_labels_by_level=None, max_rounds=3):
        """
        递归构建 RAPTOR 树。
        参数：current_level_ids:当前层参与建树的节点 ID。
            cluster_labels_by_level:手动聚类标签。如果传入，则按照指定标签分组；如果为 None，则使用 GMM 自动聚类。
            max_rounds:最大建树轮数，默认 3。用于限制父节点的最大生成轮数，避免节点数量不减少时无限循环。
        返回：最后一轮生成的父节点 ID 列表。
        每轮建树流程：
            1. 检查是否达到停止条件。
            2. 获取当前层节点的聚类标签。
            3. 根据聚类标签将节点分组。
            4. 对每个分组生成摘要。
            5. 根据摘要创建父节点。
            6. 将父节点作为下一轮的输入。
        """
        # 最大建树轮数必须大于等于 1
        if max_rounds < 1:
            raise ValueError("max_rounds 必须大于等于 1")
        # 当前参与建树的节点
        current_ids = current_level_ids.copy()
        # 最多执行 max_rounds 轮父节点创建
        for current_level in range(max_rounds):
            log.info(f"开始第{current_level}轮处理，current_ids：{json.dumps(current_ids)}")
            # 只剩一个节点时，没有必要再创建父节点
            if len(current_ids) <= 1:
                break
            if cluster_labels_by_level is not None:
                # 手动聚类模式 检查是否还有对应层级的手动聚类标签
                if current_level >= len(cluster_labels_by_level):
                    break
                cluster_labels = cluster_labels_by_level[current_level]
            else:
                # GMM 自动聚类模式 获取当前层所有节点的 Embedding
                embeddings = self._ensure_embeddings(current_ids)
                # 使用 GMM 自动生成聚类标签
                cluster_labels = self._cluster_nodes(embeddings=embeddings)
            # 根据聚类标签将节点划分成多个组
            # 相同标签的节点会被分配到同一个组
            clusters = self._group_nodes(current_ids, cluster_labels)
            # 对每个聚类生成摘要
            summaries = self._summarize_clusters(clusters)
            # 根据聚类分组和摘要创建父节点
            # 注意：这里应沿用项目原有方法签名和参数顺序
            parent_ids = self._create_parent_nodes(clusters, summaries, current_level + 1)
            # 将本轮创建的父节点作为下一轮的输入
            current_ids = parent_ids
        # 将最后一轮生成的节点记录为根节点
        self.root_nodes = current_ids.copy()
        # 返回最后一轮生成的节点 ID
        return current_ids

    def get_tree_statistics(self) -> dict:
        """
        获取 RAPTOR 树结构统计信息。
        Returns:
            total_nodes: 节点总数
            root_nodes: 根节点数量
            levels: 层级数量
            nodes_per_level: 每层节点数量
            average_children: 平均子节点数量
        """
        # 记录每个层级的节点数量
        level_counts = {}
        # 遍历所有节点，统计每层节点数量
        for node in self.nodes.values():
            if node.level not in level_counts:
                level_counts[node.level] = 0
            level_counts[node.level] += 1
        # 统计所有节点的子节点总数
        total_children = sum(len(node.children) for node in self.nodes.values())
        # 计算平均子节点数量
        average_children = total_children / max(1, len(self.nodes))
        # 返回统计结果
        return {
            "total_nodes": len(self.nodes),
            "root_nodes": len(self.root_nodes),
            "levels": len(level_counts),
            "nodes_per_level": level_counts,
            "average_children": average_children
        }


    def search(self, query:str, top_k:int=5) -> list[dict]:
        """
        在 RAPTOR 树中检索与用户问题最相关的节点。
        检索流程：
        1. 将用户问题转换为 Embedding。
        2. 遍历所有树节点，计算节点向量与查询向量的余弦相似度。
        3. 按相似度降序排序。
        4. 优先选择不同层级的节点，保证结果具有一定多样性。
        5. 返回 Top-K 检索结果。
        Args:
            query: 用户查询文本。
            top_k: 最多返回多少条结果。
        Returns:
            检索结果列表，每条结果包含：
            node_id、level、text、summary、score。
        """
        # 1、校验查询参数
        if not query or not query.strip():
            raise ValueError("查询文本不能为空")
        if not isinstance(top_k, int) or isinstance(top_k, bool) or top_k <= 0:
            raise ValueError("top_k 必须是大于 0 的整数")
        # 2、将用户查询转换为Embedding encode接收文本列表，因此需要将query包装成列表，返回结果形状为（1，向量维度）
        query_embeddings = self.embedding_model.encode([query])
        # 取出查下向量，并转换为普通Python列表
        query_embedding = query_embeddings[0].tolist()
        # 计算查询向量的模长
        query_norm = math.sqrt(sum(value * value for value in query_embedding))
        if query_norm == 0:
            raise ValueError("查询向量的模长不能为0")
        # 3、遍历所有节点，计算余弦相似度
        similarities: list[tuple[str, float]] = []
        for node_id, node in self.nodes.items():
            # 跳过没有Embedding的节点
            if node.embedding is None:
                continue
            node_embedding = node.embedding
            # 校验查询向量和节点向量维度是否一致
            if len(query_embedding) != len(node_embedding):
                raise ValueError(f"节点 {node_id} 的向量维度不一致：Query={len(query_embedding)}, Node={len(node_embedding)}")
            # 校验向量中的数值是否合法
            if not all(math.isfinite(value) for value in node_embedding):
                raise ValueError(f"节点 {node_id} 的 Embedding 包含非法数值")
            # 计算节点向量的模长。
            node_norm = math.sqrt(
                sum(value * value for value in node_embedding)
            )
            # 零向量无法计算余弦相似度，跳过该节点。
            if node_norm == 0:
                continue
            # 计算两个向量的点积。
            dot_product = sum(
                query_value * node_value
                for query_value, node_value
                in zip(query_embedding, node_embedding)
            )
            # 计算余弦相似度。
            score = dot_product / (query_norm * node_norm)
            similarities.append((node_id, score))
        # 没有可参与检索的节点。
        if not similarities:
            return []
        # 4. 按相似度从高到低排序。
        similarities.sort(key=lambda item: item[1], reverse=True)
        # 5. 优先选择不同层级的节点。
        results: list[dict] = []
        selected_node_ids: set[str] = set()
        levels_seen: set[int] = set()
        for allow_duplicate_level in (False, True):
            for node_id, score in similarities:
                if node_id in selected_node_ids:
                    continue
                node = self.nodes[node_id]
                if not allow_duplicate_level and node.level in levels_seen:
                    continue
                results.append({
                    "node_id": node_id,
                    "level": node.level,
                    "text": node.text,
                    "summary": node.summary,
                    "score": float(score)
                })
                selected_node_ids.add(node_id)
                levels_seen.add(node.level)
                if len(results) >= top_k:
                    break
            if len(results) >= top_k:
                break
        return results


def main():
    # 1. 创建叶子节点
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
    # 2. 初始化 RAPTOR 索引器
    indexer = RaptorSummarizer(nodes)
    # 3. 准备每一轮的聚类标签
    # 第一轮：5 个叶子节点，分成两个聚类
    # 第二轮：2 个父节点，合并成一个根节点
    # cluster_labels_by_level = [
    #     [0, 1, 0, 1, 0],
    #     [0, 0]
    # ]
    # 4. 从叶子节点开始，逐层构建 RAPTOR 树
    root_ids = indexer.build_tree(
        current_level_ids=list(nodes.keys()),
        # cluster_labels_by_level=cluster_labels_by_level,
        max_rounds=3
    )
    # 5. 查看最终根节点
    print("\n========== 最终根节点 ==========")
    for root_id in root_ids:
        root_node = indexer.nodes[root_id]
        print(f"\n根节点 ID：{root_node.id}")
        print(f"层级：{root_node.level}")
        print(f"摘要：{root_node.summary}")
        print(f"子节点：{root_node.children}")
        for child_id in root_node.children:
            child_node = indexer.nodes[child_id]
            print(f"子节点 {child_id} -> 父节点 {child_node.parent}")
    # 6. 统计 RAPTOR 树结构
    statistics = indexer.get_tree_statistics()
    print("\n========== RAPTOR 树结构统计 ==========")
    print(f"节点总数：{statistics['total_nodes']}")
    print(f"根节点数量：{statistics['root_nodes']}")
    print(f"层级数量：{statistics['levels']}")
    print("\n各层级节点数量：")
    for level, count in sorted(statistics["nodes_per_level"].items()):
        print(f"Level {level}：{count} 个节点")
    print(f"\n平均子节点数量：{statistics['average_children']}")

    # 6. 测试 RAPTOR 多层级检索
    print("\n========== RAPTOR 检索结果 ==========")
    query = "Java 有哪些主要特点？"
    results = indexer.search(query=query, top_k=3)
    for index, result in enumerate(results, start=1):
        print(f"\n排名：{index}")
        print(f"节点 ID：{result['node_id']}")
        print(f"层级：{result['level']}")
        print(f"相似度：{result['score']:.4f}")
        print(f"文本：{result['text']}")
        print(f"摘要：{result['summary']}")


if __name__ == "__main__":
    main()








