"""
混合检索器

1、分别调用已有的 SparseRetriever 和 DenseRetriever。
2、根据文档 ID 合并两路检索结果。
3、使用 RRF 计算融合分数。
4、按融合分数排序并返回 Top-K。
"""
import json

from book.chapter3.rag.retriever.cross_encoder_reranker import CrossEncoderReranker
from book.chapter3.rag.retriever.dense_retriever import DenseRetriever
from book.chapter3.rag.retriever.sparse_retriever_BM25 import SparseRetriever


class HybridRetriever:
    """
    混合检索器：组合 SparseRetriever 和 DenseRetriever，使用RRF（Reciprocal Rank Fusion）融合两路检索结果
    """
    def __init__(self, sparse_retriever: SparseRetriever, dense_retriever:DenseRetriever, rrf_k: int=60):
        if isinstance(rrf_k, bool) or not isinstance(rrf_k, int) or rrf_k <= 0:
            raise ValueError("rrf_k必须是正整数")
        self.sparse_retriever = sparse_retriever
        self.dense_retriever = dense_retriever
        self.rrf_k = rrf_k

    def search(self, query, sparse_top_k=5, dense_top_k = 5, top_k = 5):
        """
        执行混合检索
        返回字段
        - id: 文档ID
        - text:文档内容
        - sparse_score:BM25原始分数，未召回时为None
        - dense_score:Dense原始分数，未召回时为None
        - rrf_score：RRF融合分数
        """
        if not isinstance(query, str) or not query.strip():
            raise ValueError("query必须是非空字符串")
        self._validate_top_k(sparse_top_k, "sparse_top_k")
        self._validate_top_k(dense_top_k, "dense_top_k")
        self._validate_top_k(top_k, "top_k")
        # 1、分别执行稀疏检索和稠密检索
        sparse_result = self.sparse_retriever.search(query=query, top_k=sparse_top_k)
        dense_result = self.dense_retriever.search(query=query, top_k=dense_top_k)
        # 2、根据文档ID合并两路结果
        merged={}
        self._merge_results(merged, sparse_result, source="sparse")
        self._merge_results(merged, dense_result, source="dense")
        # 3、按各自检索结果中的排名计算RRF分数
        self._calculate_rrf(sparse_result, merged)
        self._calculate_rrf(dense_result, merged)
        # 4、按RRF分数降序排列
        ranked_result = sorted(merged.values(), key=lambda item: item["rrf_score"], reverse=True)
        # 5、返回最终Top-k
        return ranked_result[:top_k]

    @staticmethod
    def _validate_top_k(top_k: int, name: str):
        if isinstance(top_k, bool) or not isinstance(top_k, int) or top_k <= 0:
            raise ValueError(f"{name}必须是正整数")

    @staticmethod
    def _merge_results(merged, results, source):
        """
        根据文档ID合并检索结果，并保留原始分数
        """
        seen_ids = set()
        for result in results:
            doc_id = result["id"]
            text = result["text"]
            score = result["score"]
            if doc_id in seen_ids:
                raise ValueError(f"{source}检索结果中存在重复文档")
            seen_ids.add(doc_id)
            if doc_id not in merged:
                merged[doc_id] = {
                    "id": doc_id,
                    "text": text,
                    "sparse_score": None,
                    "dense_score":None,
                    "rrf_score": 0.0
                }
            elif merged[doc_id]['text'] != text:
                raise ValueError(f"文档ID相同但文本不一致：{doc_id}")
            score_key = f"{source}_score"
            merged[doc_id][score_key] = score

    def _calculate_rrf(self, result, merged):
        """根据检索结果排名，累加RRF分数"""
        for index, item in enumerate(result, start=1):
            doc_id = item["id"]
            merged[doc_id]["rrf_score"] += 1/(self.rrf_k + index)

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
    query = "Java 应该怎样入门学习？"
    sparse_retriever = SparseRetriever()
    sparse_retriever.index_documents(documents)
    dense_retriever = DenseRetriever()
    dense_retriever.index_documents(documents)
    hybrid_retriever = HybridRetriever(sparse_retriever, dense_retriever, rrf_k=60)
    hybrid_results = hybrid_retriever.search(query, 3, 3, 3)
    # print(json.dumps(hybrid_results, ensure_ascii=False, indent=2))

    # 再通过 Cross-Encoder 重排序，返回前 3 篇
    reranker = CrossEncoderReranker()
    results = reranker.rerank(
        query=query,
        documents=hybrid_results,
        top_k=3,
    )

    for item in results:
        print(item)
