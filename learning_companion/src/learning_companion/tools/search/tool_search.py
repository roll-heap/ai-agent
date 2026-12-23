import re
from dataclasses import dataclass, field
from uuid import UUID

from learning_companion.infrastructure.persistence.database.model import Tool
from learning_companion.tools.catalog import ToolCatalog


@dataclass
class ToolExecutionSession:
    """一次graph invocation内的工具披露状态"""
    disclosed_tools: dict[UUID, int] = field(default_factory=dict)

    def disclose(self, tool_id: UUID, version: int) -> None:
        self.disclosed_tools[tool_id] = version

    def get_disclosed_version(self, tool_id: UUID) -> int | None:
        return self.disclosed_tools.get(tool_id)


class ToolSearch:
    MAX_RESULTS = 5

    async def search(self,*,query:str, catalog:ToolCatalog, execution_session:ToolExecutionSession) -> list[dict]:
        """
        根据用户当前任务搜索可用工具。

        ToolCatalog 是请求级对象，由调用方传入，
        ToolSearch 本身不持有数据库 Session。

        这是 V1 轻量关键词检索，不引入 Embedding、向量数据库或 Reranker。
        这里有一个明确限制：中文分词效果有限，不能把这个简单 tokenizer 当成成熟中文搜索引擎。V1 先依赖工具名称、关键词和描述中的直接匹配，后续根据实际检索效果再决定是否扩展。
        """
        if not query.strip():
            return []
        tools = await catalog.list_active()
        query_tokens = self._tokenize(query)
        candidates = []
        for tool in tools:
            text = " ".join([
                tool.name,
                tool.name,
                tool.description,
                tool.category,
                *tool.keywords
            ])
            searchable_tokens = self._tokenize(text)
            matched = query_tokens.intersection(searchable_tokens)
            if not matched:
                continue
            score = len(matched)
            candidates.append((score, tool))
        candidates.sort(key=lambda item: (-item[0], item[1].category, item[1].name))
        results = []
        for _, tool in candidates[:self.MAX_RESULTS]:
            execution_session.disclose(tool.id, tool.version)
            results.append({
                "name":tool.name,
                "description":tool.description,
                "input_schema":tool.input_schema,
                "version":tool.version
            })
        return results

    @staticmethod
    def _tokenize(text: str) -> set[str]:
        return {
            token.lower()
            for token in re.findall(r"[\w]+", text)
            if len(token) > 1
        }