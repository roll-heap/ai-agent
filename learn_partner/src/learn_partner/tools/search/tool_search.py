import re
from dataclasses import dataclass, field
from uuid import UUID

import jieba
from rank_bm25 import BM25Plus

from learn_partner.infrastructure.persistence.database.model import Tool
from learn_partner.tools.catalog import ToolCatalog


@dataclass
class ToolExecutionSession:
    """一次graph invocation内的工具披露状态"""
    discovered_tools: dict[UUID, int] = field(default_factory=dict)
    detailed_tools: dict[UUID, int] = field(default_factory=dict)

    def discover(self, tool_id: UUID, version: int) -> None:
        """记录第一级搜索发现，并使此前的详情披露失效。"""
        self.discovered_tools[tool_id] = version
        self.detailed_tools.pop(tool_id, None)

    def get_discovered_version(self, tool_id: UUID) -> int | None:
        return self.discovered_tools.get(tool_id)

    def disclose_detail(self, tool_id: UUID, version: int) -> None:
        """记录第二级完整定义披露。"""
        self.detailed_tools[tool_id] = version

    def get_detailed_version(self, tool_id: UUID) -> int | None:
        return self.detailed_tools.get(tool_id)


class ToolSearch:
    """基于 BM25 的工具稀疏检索。"""

    MAX_RESULTS = 5
    # 字段权重：工具名称 > 关键词 > 描述、分类
    NAME_WEIGHT = 3
    KEYWORD_WEIGHT = 2
    # 相对于最高相关性分数的最低保留比例
    MIN_SCORE_RATIO = 0.5
    TOKEN_PATTERN = re.compile(r"[a-zA-Z0-9]+|[\u4e00-\u9fff]+")


    async def search(self,*,query:str, catalog:ToolCatalog, execution_session:ToolExecutionSession) -> list[dict]:
        """
        根据用户当前任务搜索可用工具。
        ToolCatalog 是请求级对象，由调用方传入，
        ToolSearch 本身不持有数据库 Session。

        使用 BM25Plus 进行稀疏检索，jieba 负责中文分词。
        每次搜索根据当前 active 工具重建索引，避免索引与数据库
        中的工具定义状态不一致。
        """
        if not query or not query.strip():
            return []
        tools = await catalog.list_active()
        if not tools:
            return []
        tokenizer = self._build_tokenizer(tools)
        query_tokens = self._tokenize(query, tokenizer)
        if not query_tokens:
            return []
        # 查询词去重，避免重复词对BM25分数产生额外影响
        query_tokens = list(dict.fromkeys(query_tokens))
        # 将工具内容构建成一个文档
        documents = [self._build_document(tool, tokenizer) for tool in tools]
        # 先过滤没有任何查询词交集的工具，BM25Plus存在非匹配文档的基础分数，不能直接将所有分数
        # 大于零的文档都视为匹配结果
        query_token_set = set(query_tokens)

        matched_indices = [index for index, document in enumerate(documents) if query_token_set.intersection(document)]
        if not matched_indices:
            return []
        bm25 = BM25Plus(documents)
        scores = bm25.get_scores(query_tokens)

        # 去除 BM25Plus 为每个文档增加的统一 Delta 基础分数。
        # 只保留查询词实际匹配产生的贡献。
        baseline_score = bm25.delta * sum(bm25.idf.get(token, 0.0) for token in query_tokens)
        relevance_scores = [max(0.0, float(score) - baseline_score) for score in scores]
        # 获取候选工具中的最高相关性分数
        best_score = max(relevance_scores[index] for index in matched_indices)
        if best_score <= 0:
            return []
        # 根据最高分进行相对相关性过滤
        min_score = best_score * self.MIN_SCORE_RATIO
        candidates = [(relevance_scores[index], tools[index]) for index in matched_indices if relevance_scores[index] >= min_score]


        candidates.sort(key=lambda item:(
            -item[0],
            item[1].category,
            item[1].name
        ))

        results = []
        for _, tool in candidates[:self.MAX_RESULTS]:
            execution_session.discover(tool.id, tool.version)
            results.append({
                "id": str(tool.id),
                "name": tool.name,
                "category": tool.category,
                "summary": tool.summary,
                "keywords": tool.keywords,
            })
        return results

    @staticmethod
    def _build_tokenizer(tools) -> jieba.Tokenizer:
        """
        创建本次搜索独立的分词器。

        将工具名称、分类和关键词加入词典，帮助 jieba
        识别项目领域词汇，避免修改 jieba 的全局分词状态。
        """
        tokenizer = jieba.Tokenizer()
        for tool in tools:
            terms = [tool.name, tool.category, *tool.keywords]
            for term in terms:
                if term and term.strip():
                    tokenizer.add_word(term.strip())

        return tokenizer

    def _build_document(self, tool, tokenizer) -> list[str]:
        """
        构造 BM25 文档。

        通过重复字段 Token 实现简单的字段权重：
        - 工具名称：3 倍
        - 关键词：2 倍
        - 摘要：1 倍
        - 描述：1 倍
        - 分类：1 倍
        """
        name_tokens = self._tokenize(tool.name, tokenizer)
        keyword_tokens = self._tokenize(" ".join(tool.keywords), tokenizer)
        summary_tokens = self._tokenize(tool.summary, tokenizer)
        description_tokens = self._tokenize(tool.description, tokenizer)
        category_tokens = self._tokenize(tool.category, tokenizer)

        return (
            name_tokens * self.NAME_WEIGHT
            + keyword_tokens * self.KEYWORD_WEIGHT
            + summary_tokens
            + description_tokens
            + category_tokens
        )

    def _tokenize(self, text: str, tokenizer: jieba.Tokenizer,) -> list[str]:
        """中文分词，并提取英文单词和数字。"""
        if not text:
            return []
        tokens = []
        for word in tokenizer.lcut(text):
            for token in self.TOKEN_PATTERN.findall(word.lower()):
                # 过滤单字符噪声。
                if len(token) > 1:
                    tokens.append(token)
        return tokens