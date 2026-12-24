import re

from llama_index.core import Document
from llama_index.core.node_parser import SemanticSplitterNodeParser, SentenceSplitter
from typing import Any

from dataclasses import dataclass

from learning_companion.infrastructure.document_processing.models import ParsedDocument
from learning_companion.llm.embedding_adapter import LangChainEmbeddingAdapter


@dataclass(slots=True)
class ChunkDraft:
    """
    切分阶段产生的临时 Chunk。
    注意：
    这里还没有持久化数据库 ID。
    KnowledgeProcessingService 会负责将其转换成
    KnowledgeChunk ORM 对象。
    """
    chunk_index:int
    content:str
    chunk_type:str
    heading_path:list[str]
    source_locator:dict[str, Any]
    chunk_metadata:dict[str, Any]

class SemanticDocumentChunker:
    """
    基于 LlamaIndex SemanticSplitterNodeParser 的语义切分器。

    设计原则：

    1. 语义切分负责识别上下文边界。
    2. SentenceSplitter 负责超长文本兜底。
    3. 表格、代码和公式不参与普通正文的语义切分。
    4. 保留章节路径与原始文档位置。
    """
    def __init__(
            self,
            embedding_adapter: LangChainEmbeddingAdapter,
            breakpoint_percentile_threshold:int=95,
            buffer_size:int=1,
            chunk_size:int=512,
            chunk_overlap:int=0
    ) -> None:
        # 中文分句规则。
        # SemanticSplitterNodeParser 默认分句逻辑偏向英文，
        # 所以这里明确提供项目自己的中文分句函数。
        self._semantic_parser = SemanticSplitterNodeParser(
            embed_model = embedding_adapter,
            breakpoint_percentile_threshold=breakpoint_percentile_threshold,
            buffer_size=buffer_size,
            sentence_splitter=self._split_sentences,
            include_metadata=False,
            include_prev_next_rel=False,
        )
        # 语义切分后的长度兜底。 SentenceSplitter 按 Token 数量控制 Chunk 长度，不是按字符数。
        self._fallback_splitter = SentenceSplitter(chunk_size=chunk_size, chunk_overlap=chunk_overlap)

    def _chunk_text_group(self, blocks:list,start_index:int) -> list[ChunkDraft]:
        """
        对同一个章节路径下的连续正文进行语义切分。
        """
        # 使用换行连接原始 Block。后续通过文本区间映射，尽可能恢复原始来源位置。
        content_parts = [block.content for block in blocks]
        combined_text = "\n".join(content_parts)
        if not combined_text.strip():
            return []
        # SemanticSplitterNodeParser 是同步接口。
        # 上层 Service 会通过 asyncio.to_thread 调用整个 chunk 方法，
        # 避免在 FastAPI 事件循环中执行同步 Embedding 请求。
        nodes = self._semantic_parser.get_nodes_from_documents([Document(text=combined_text)])
        result: list[ChunkDraft] = []
        for node in nodes:
            node_content = node.get_content().strip()
            if not node_content:
                continue
            # 对语义切分产生的超长内容再次切分。================================
            fallback_nodes = self._fallback_splitter.get_nodes_from_documents([Document(text=node_content)])
            for fallback_node in fallback_nodes:
                content = fallback_node.get_content().strip()
                if not content:
                    continue
                # 根据文本内容定位原始 Block
                source_locator = self._locate_source(content=content, blocks=blocks)
                result.append(
                    ChunkDraft(
                        chunk_index=start_index + len(result),
                        content=content,
                        chunk_type="text",
                        heading_path=list(blocks[0].heading_path),
                        source_locator=source_locator,
                        chunk_metadata={},
                    )
                )

        return result

    @staticmethod
    def _chunk_special_block(block, chunk_index: int,) -> list[ChunkDraft]:
        """
        表格、代码和公式独立生成 Chunk。
        暂时不对这些结构做语义切分，
        避免破坏表格结构或代码完整性。
        """
        if not block.content.strip():
            return []
        return [
            ChunkDraft(
                chunk_index=chunk_index,
                content=block.content,
                chunk_type=block.block_type,
                heading_path=list(block.heading_path),
                source_locator=dict(block.source_locator),
                chunk_metadata={},
            )
        ]

    @staticmethod
    def _split_sentences(text: str) -> list[str]:
        """
        中文句子切分函数。
        按照中文和英文常见句末标点进行切分，
        同时保留原始文本内容。
        使用零宽边界，避免切分时丢失标点。
        """
        if not text:
            return []
        parts = re.split(r"(?<=[。！？!?；;])|(?<=[.!?])(?=\s+)|(?<=\n)", text)
        return [part for part in parts if part]

    @staticmethod
    def _locate_source(content: str, blocks: list,) -> dict[str, Any]:
        """
        根据 Chunk 文本定位来源 Block。

        这是一个初步映射方案：
        如果一个 Chunk 跨越多个 Block，则收集相关 Block 的位置。

        由于语义切分可能调整空白和文本边界，
        不能保证所有情况下都能精确恢复原始字符区间。
        """

        matched_blocks = []

        for block in blocks:
            if block.content and (block.content in content or content in block.content):
                matched_blocks.append(block)

        if not matched_blocks:
            return {}

        return {
            "block_indexes": [block.block_index for block in matched_blocks],
            "source_locators": [block.source_locator for block in matched_blocks if block.source_locator]
        }


    def chunk(self, parsed_document: ParsedDocument) -> list[ChunkDraft]:
        """
        将解析后的文档转换为 ChunkDraft 列表。
        """
        chunks: list[ChunkDraft] = []
        # 正文按连续的 heading_path 分组。这样不同章节的内容不会被混在一起切分。
        text_groups:list[list] = []
        current_group:list=[]
        current_heading_path:list[str]|None = None

        def flush_text_group() -> None:
            """
            将当前正文组提交给语义切分器
            """
            nonlocal current_group
            if not current_group:
                return
            chunks.extend(self._chunk_text_group(current_group, start_index=len(chunks)))
            current_group=[]

        for block in parsed_document.blocks:
            if block.block_type == "text":
                if current_heading_path is not None and block.heading_path != current_heading_path:
                    flush_text_group()
                current_heading_path = list(block.heading_path)
                current_group.append(block)
            else:
                # 表格、代码、公式不与正文混合
                flush_text_group()
                current_heading_path = None
                chunks.extend(self._chunk_special_block(block=block, chunk_index=len(chunks)))
        flush_text_group()
        # 最终统一重新编号
        for index, chunk in enumerate(chunks):
            chunk.chunk_index = index
        return chunks