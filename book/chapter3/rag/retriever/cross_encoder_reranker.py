import torch
from transformers import AutoTokenizer, AutoModelForSequenceClassification

from server.common import AgentUtils
"""
BAAI/bge-reranker-base：文本重排序模型
它的作用是：对初步检索出来的文档重新计算相关性分数，按照相关性重新排序，让更符合用户问题的文档排在前面。
它采用 Cross-Encoder（交叉编码器）架构。
与 Dense Retrieval 不同，它不是分别计算 Query 和 Document 的向量，再计算余弦相似度。
而是将 Query 和 Document 组合起来，一起输入模型。

RRF：只是融合稀疏检索和稠密检索的排名，并没有真正深入判断每篇文档与用户问题的语义相关程度
"""

class CrossEncoderReranker:
    def __init__(self, model_name="BAAI/bge-reranker-base", device=None, max_length=512):
        # 自动选择推理设备
        if device is None:
            if torch.cuda.is_available():
                device="cuda"
            elif torch.backends.mps.is_available():
                device = "mps"
            else:
                device = "cpu"
        self.device = device
        self.max_length = max_length
        # 加载Tokenizer和Cross-Encoder模型
        project_path = AgentUtils.get_project_root(project_name="ai-agent")
        cache_dir = project_path / "cache" / "hugging_face_cache" / model_name
        cache_dir.mkdir(parents=True, exist_ok=True)
        self.tokenizer = AutoTokenizer.from_pretrained(
            pretrained_model_name_or_path=model_name,
            revision="main",
            cache_dir=cache_dir,
            local_files_only=False  # 是否使用本地缓存文件
        )
        self.model = AutoModelForSequenceClassification.from_pretrained(
            pretrained_model_name_or_path=model_name,
            revision="main",
            cache_dir=cache_dir,
            local_files_only=False  # 是否使用本地缓存文件
        ).to(device).eval()

    def rerank(self, query, documents, top_k=5):
        """
        对RRF候选文档进行重排序
        输入：
         [
            {"id": "doc1", "text": "...", "rrf_score": 0.03},
            ...
        ]
        输出：
        原有字段 + rerank_score
        """
        if not isinstance(query, str) or not query.strip():
            raise ValueError("query必须是非空字符串")
        if isinstance(top_k, bool) or not isinstance(top_k, int) or top_k <= 0:
            raise ValueError("top_k必须是正整数")
        if not documents:
            return []
        # 1、提取候选文档文本
        texts = [doc["text"]  for doc in documents]
        # 2、构造Query-Document输入对 self.tokenizer() => self.tokenizer.__call__()
        inputs = self.tokenizer.__call__(
            [query] * len(texts),
            texts,
            padding=True,
            truncation=True,
            max_length=self.max_length,
            return_tensors="pt"
        ).to(self.device)
        # 3、模型推理，获取相关性分数
        with torch.no_grad():
            logits = self.model(**inputs).logits.squeeze(-1)

        scores = logits.float().reshape(-1)
        if not torch.isfinite(scores).all():
            raise RuntimeError("Cross-Encoder 输出了非有限分数")
        scores = scores.cpu().tolist()
        # 4、保留原始检索结果，增加冲排序分数
        reranked_results = []
        for doc, score in zip(documents, scores):
            result = dict(doc)
            result["rerank_score"]=float(score)
            reranked_results.append(result)
        # 5、按Cross-Encoder分数降序排列
        reranked_results.sort(key=lambda item:item["rerank_score"], reverse=True)
        return reranked_results[:top_k]
