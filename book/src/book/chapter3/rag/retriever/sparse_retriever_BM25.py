"""
稀疏检索器
"""
import re
from typing import Any

from rank_bm25 import BM25Okapi


class SparseRetriever:
    """
    基于BM25的稀疏检索器：查询阶段使用的分词检索器
    职责：
    1、对文档和查询进行分词
    2、根据文档集合构建BM25索引
    3、根据查询计算文档相关性得分  TF-IDF
    4、返回Top-k检索结果
    """

    def __init__(self):
        # BM25 检索模型，索引构建后初始化
        self.bm25: BM25Okapi | None = None
        # 保存原始文档
        self.documents: list[dict[str, Any]] = []
        # 保存分词后的文档语料
        # 注意：其顺序必须与documents保持一致
        self.tokenized_corpus: list[list[str]] = []

    def tokenize(self, text: str) -> list[str]:
        """
        文本分词
        规则：
        1、英文同意转换为小写
        2、保留数字、字母、下划线和连字符
        3、返回Token列表
        """
        if not isinstance(text, str):
            raise TypeError("text 必须是字符串")
        text = text.lower()
        # 提取字母、数字、下划线和连字符组成的词语
        tokens = re.findall(r"[a-z0-9_-]+", text)
        return tokens

    def index_documents(self, documents: list[dict[str, Any]]) -> None:
        """
        构建文档索引
        documents格式：
        [
            {"id": "doc1", "text": "Java is a programming language"},
            {"id": "doc2", "text": "Python is used in AI"}
        ]
        """
        if not isinstance(documents, list):
            raise TypeError("documents 必须是列表")
        if not documents:
            raise ValueError("documents不能为空")
        new_documents = []
        new_tokenized_corpus = []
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
                raise ValueError(f"文档ID重复：{doc_id}")
            if not isinstance(doc_text, str):
                raise TypeError(f"文档{doc_id}的text必须是字符串")
            document_ids.add(doc_id)
            # 保存原始文档
            new_documents.append(document)
            # 对文档进行分词
            tokens = self.tokenize(doc_text)
            new_tokenized_corpus.append(tokens)
        # BM25要求预料中的文档至少有一个Token
        if not any(new_tokenized_corpus):
            raise ValueError("所有文档分词结果均为空，无法构建索引")
        # 使用BM25Okapi构建索引
        self.bm25 = BM25Okapi(new_tokenized_corpus)
        # 索引构建成功后，在更新内部状态
        self.documents = new_documents
        self.tokenized_corpus = new_tokenized_corpus

    def search(self, query: str, top_k: int = 3) -> list[dict[str, Any]]:
        """
        根据查询检查文档，返回Top-K结果
        """
        # 检查索引是否已经构建
        if self.bm25 is None:
            raise RuntimeError("请先调用index_documents构建索引")
        if not isinstance(query, str):
            raise TypeError("query必须是字符串")
        if not isinstance(top_k, int) or isinstance(top_k, bool):
            raise TypeError("top_k必须是整数")
        if top_k <= 0:
            raise ValueError("top_k必须大于0")
        # 对查询进行分词
        query_token = self.tokenize(query)
        if not query_token:
            return []
        # 获取每篇文档对应的BM25得分
        scores = self.bm25.get_scores(query_token)
        # 构建文档索引与得分的对应关系
        scored_documents = []
        for index, score in enumerate(scores):
            scored_documents.append({
                "document":self.documents[index],
                "score": score
            })
        # 按照BM25得分降序排列
        scored_documents.sort(key=lambda item: item["score"], reverse=True)
        # 返回Top-k结果
        results = []
        for item in scored_documents[:top_k]:
            results.append({
                "id":item["document"]["id"],
                "text":item["document"]["text"],
                "score":item["score"]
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
    # 创建稀疏检索器
    retriever = SparseRetriever()
    # 构建索引
    retriever.index_documents(documents)
    # 执行检索
    results = retriever.search(query="Java programing", top_k=3)
    # 打印检索结果
    print("检查结果：")
    for item in results:
        print(f"ID:{item['id']},\nScore: {item['score']:.4f},\nText: {item['text']}")
