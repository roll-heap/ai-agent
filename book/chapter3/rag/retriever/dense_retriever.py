"""
稠密检索器
"""
from typing import Any

import numpy as np
import ollama


class DenseRetriever:
    """
    基于 Embedding和余弦相似度的稠密检索器
    职责：
    1、将文档转换为绸密向量
    2、保存文档及其对应向量
    3、将查询转换为向量
    4、计算查询与文档的余弦相似度
    5、返回Top-k检索结果
    """
    def __init__(self, model: str = 'qwen3-embedding:4b'):
        # Embedding模型名称
        self.model=model
        # 保存原始文档
        self.documents: list[dict[str,Any]] = []
        # 保存文档对应的Embedding向量
        self.embeddings: list[np.ndarray] = []

    def embed(self, text: str) -> np.ndarray:
        """
        将文本转换为绸密向量
        """
        if not isinstance(text, str):
            raise TypeError("text必须是字符串")
        if not text.strip():
            raise ValueError("text不能为空")
        # 调用Ollama Embedding接口
        embed = ollama.embed(model=self.model, input=text)
        # 获取文本对应的向量
        embedding = np.asarray(embed.embeddings[0], dtype=np.float32)
        if embedding.ndim != 1 or embedding.size == 0:
            raise ValueError("Embedding 模型返回了无效向量")
        return embedding

    def index_documents(self, documents: list[dict[str, Any]]) -> None:
        """
        对文档进行Embedding,并构建稠密向量索引
        documents格式：
              [
            {"id": "doc1", "text": "Java is a programming language"},
            {"id": "doc2", "text": "Python is used in AI"}
        ]
        """
        if not isinstance(documents, list):
            raise TypeError("documents必须是列表")
        if not documents:
            raise ValueError("documents不能为空")
        new_documents = []
        new_embeddings = []
        document_ids = set()
        for document in documents:
            if not isinstance(document, dict):
                raise TypeError("每篇文档必须是字典")
            if "id" not in document or "text" not in document:
                raise ValueError("文档必须包含id和text字段")
            doc_id = document["id"]
            doc_text = document["text"]
            if not isinstance(doc_id, str) or not doc_id.strip():
                raise ValueError("文档id必须是非空字符串")
            if doc_id in document_ids:
                raise ValueError(f"文档id重复:{doc_id}")
            if not isinstance(doc_text, str) or not doc_text.strip():
                raise ValueError(f"文档{doc_id}的text必须是非空字符串")
            document_ids.add(doc_id)
            # 将文档转换为Embedding向量
            embedding = self.embed(doc_text)
            if new_embeddings:
                if embedding.shape != new_embeddings[0].shape:
                    raise ValueError("Embedding向量维度不一致")
            new_documents.append(dict(document))
            new_embeddings.append(embedding)
        # 所有文档向量生成成功后，再更新索引
        self.documents = new_documents
        self.embeddings = new_embeddings

    @staticmethod
    def cosine_similarity(vectory_a: np.ndarray, vectory_b: np.ndarray) -> float:
        """
        计算两个向量的余弦相似度
        """
        norm_a = np.linalg.norm(vectory_a)
        norm_b = np.linalg.norm(vectory_b)
        if norm_a == 0 or norm_b == 0:
            raise ValueError("不能计算零向量的余弦相似度")
        similarity = np.dot(vectory_a, vectory_b) / (norm_a * norm_b)
        return float(similarity)

    def search(self, query: str, top_k:int = 3) -> list[dict[str, Any]]:
        """
        根据查询执行稠密向量检索，返回Top-k结果
        """
        if not self.embeddings:
            raise RuntimeError("请先调用index_documents构建索引")
        if not isinstance(query, str):
            raise TypeError("query必须是字符串")
        if not isinstance(top_k, int) or isinstance(top_k, bool):
            raise TypeError("top_k必须是整数")
        if top_k <=0:
            raise ValueError("top_k必须大于0")
        if not query.strip():
            return []
        # 将query转换为Embedding向量
        query_embedding = self.embed(query)
        # 计算query与每篇文档的相似度
        scored_documents = []
        for index, document_embedding in enumerate(self.embeddings):
            if query_embedding.shape != document_embedding.shape:
                raise ValueError("query与文档向量维度不一致")
            score = self.cosine_similarity(query_embedding, document_embedding)
            scored_documents.append({
                "document": self.documents[index],
                "score": score
            })

        # 按照相似度进行排列
        scored_documents.sort(key=lambda item: item["score"], reverse=True)
        # 返回Top-k结果
        results = []
        for item in scored_documents[:top_k]:
            results.append({
                "id":item["document"]["id"],
                "text":item["document"]["text"],
                "score": item["score"]
            })
        return results

if __name__=="__main__":
    # 测试文档
    documents = [
        {
            "id": "doc1",
            "text": "Java is a popular programming language"
        },
        {
            "id": "doc2",
            "text": "Python is widely used in artificial intelligence"
        },
        {
            "id": "doc3",
            "text": "Java and Python are both programming languages"
        },
        {
            "id": "doc4",
            "text": "BM25 is an algorithm used in information retrieval"
        },
        {
            "id": "doc5",
            "text": "Dense embedding supports semantic search"
        }
    ]
    # 创建稠密检索器
    retriever = DenseRetriever()
    # 构建文档向量索引
    retriever.index_documents(documents)
    # 执行检索
    results = retriever.search(query="Java 应该怎样入门学习？", top_k=3)
    # 打印检索结果
    print("检索结果：")
    for item in results:
        print(f"ID: {item['id']}, \nScore: {item['score']:.4f}, \nText: {item['text']}")

