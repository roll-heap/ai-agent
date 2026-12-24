from typing import Sequence

from langchain_core.embeddings import Embeddings
from pydantic import PrivateAttr

from llama_index.core.base.embeddings.base import BaseEmbedding


class LangChainEmbeddingAdapter(BaseEmbedding):
    """
     将 LangChain Embeddings 适配为 LlamaIndex BaseEmbedding。

     业务层继续使用 LangChain Embeddings 抽象，
     不需要为了语义切分额外维护一套 Embedding 实现。

     这是跨框架适配层。后续如果升级 LlamaIndex Core，需要核对 BaseEmbedding 的抽象方法签名是否发生变化。
     """
    _embeddings:Embeddings = PrivateAttr()

    def __init__(self, embeddings:Embeddings, model_name:str = "langchain-embedding-adapter") -> None:
        super().__init__(model_name=model_name)
        # 使用Pydantic PrivateAttr保存非模型字段
        self._embeddings = embeddings

    def _get_query_embedding(self, query: str) -> list[float]:
        """同步获取Query向量"""
        return self._embeddings.embed_query(query)

    async def _aget_query_embedding(self, query: str) -> list[float]:
        """异步获取Query向量"""
        return await self._embeddings.aembed_query(query)

    def _get_text_embedding(self, text: str) -> list[float]:
        """同步获取单条文本向量。"""
        return self._embeddings.embed_documents([text])[0]

    async def _aget_text_embedding(self, text: str,) -> list[float]:
        """异步获取单条文本向量。"""
        return (await self._embeddings.aembed_documents([text]))[0]

    def _get_text_embeddings(self, texts: Sequence[str],) -> list[list[float]]:
        """同步批量获取文本向量。"""
        return self._embeddings.embed_documents(list(texts))

    async def _aget_text_embeddings(self, texts: Sequence[str],) -> list[list[float]]:
        """异步批量获取文本向量。"""
        return await self._embeddings.aembed_documents(list(texts))
