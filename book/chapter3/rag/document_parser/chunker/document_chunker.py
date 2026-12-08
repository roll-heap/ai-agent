import uuid

import re

from transformers import AutoTokenizer
from typing import Any

from dataclasses import dataclass, field

from book.chapter3.rag.document_parser.models import ParseDocument
from common.utils import AgentUtils


@dataclass
class ChunkDocument:
    """
    切分后的文档片段
    """
    chunk_id: str
    document_id: str
    content: str
    chunk_index: int
    metadata: dict[str, Any] = field(default_factory=dict)


class DocumentChunker:
    """
    结构u感知文档切分器
    切分策略：
    1、优先按照段落切分
    2、超长段落按照句子切分
    3、超长句子按照Token窗口切分
    4、相邻chunk保留Token Overlap
    """

    def __init__(
            self,
            model: str = 'Qwen/Qwen3-Embedding-4B',
            chunk_size: int = 512,
            chunk_overlap: int = 64
    ):
        if chunk_size <= 0:
            raise ValueError("chunk_size必须大于0")
        if chunk_overlap < 0 or chunk_overlap >= chunk_size:
            raise ValueError('chunk_overlap 必须大于等于0且小于chunk_size')
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        # 使用与Embedding模型对应的tokenizer
        project_path = AgentUtils.get_project_root(project_name="ai-agent")
        cache_dir = project_path / "cache" / "hugging_face_cache" / model
        cache_dir.mkdir(parents=True, exist_ok=True)
        self.tokenizer = AutoTokenizer.from_pretrained(
            pretrained_model_name_or_path=model,
            revision="main",
            cache_dir=cache_dir,
            local_files_only=True  # 是否使用本地缓存文件
        )

    def _token_count(self, text: str) -> int:
        """
        计算文本Token数量，不添加特殊Token
        """
        return len(self.tokenizer.encode(text=text, add_special_tokens=False))

    @staticmethod
    def _split_blocks(content: str) -> list[dict]:
        """
        按空行拆分普通段落，markdown代码围栏内部的空行不作为段落分隔符
        """
        blocks = []
        lines = []
        in_code_block = False
        fence_char = None
        fence_length = 0
        heading_stack = []
        for line in content.splitlines():
            stripped = line.strip()
            # 识别Markdown代码块围栏
            if not in_code_block:
                match = re.match(r"^ {0,3}(`{3,}|~{3,})", line)
                if match:
                    fence = match.group(1)
                    in_code_block = True
                    fence_char = fence[0]
                    fence_length = len(fence)
                    lines.append(line)
                    continue
            else:
                closing = (r"^ {0,3}"
                           + re.escape(fence_char)
                           + r"{"
                           + str(fence_length)
                           + r",}\s*$"
                           )
                lines.append(line)
                if re.match(closing, line):
                    in_code_block = False
                    fence_char = None
                    fence_length = 0
                continue
            # 只在代码块外识别Markdown标题
            heading = re.match(r"^ {0,3}(#{1,6})\s+(.+?)\s*#*\s*$", line)
            if heading:
                if lines and any(item.strip() for item in lines):
                    blocks.append({
                        "content": '\n'.join(lines).strip(),
                        "headings": list(heading_stack)
                    })
                lines = []
                level = len(heading.group(1))
                title = heading.group(2).strip()
                heading_stack = [item for item in heading_stack if item["level"] < level]
                heading_stack.append({
                    "level": level,
                    "title": title
                })
                blocks.append({
                    "content": title.strip(),
                    "headings": list(heading_stack)
                })
                continue
            # 普通文本中的空行作为段落分隔符
            if not in_code_block and not stripped:
                if lines and any(item.strip() for item in lines):
                    blocks.append({
                        "content": "\n".join(lines).strip(),
                        "headings": list(heading_stack)
                    })
                lines = []
                continue
            lines.append(line)
        if lines and any(item.strip() for item in lines):
            blocks.append({
                "content": "\n".join(lines).strip(),
                "headings": list(heading_stack)
            })
        return blocks

    def _split_long_block(self, text: str) -> list[str]:
        """
        超长段落优先按照句子切分，如果单个句子仍然超长，则使用Token窗口切分
        """
        if self._token_count(text) <= self.chunk_size:
            return [text]
        # 代码块不按句子拆，避免破环代码结构
        if text.lstrip().startswith(("```", "~~~")):
            return self._split_by_tokens(text)
        sentences = re.split(
            r"(?<=[。！？.!?；;])\s*",
            text,
        )
        result = []
        current = ''
        for sentence in sentences:
            if not sentence:
                continue
            candidate = (current + '\n' + sentence if current else sentence)
            if self._token_count(candidate) <= self.chunk_size:
                current = candidate
                continue
            if current:
                result.append(current)
            # 单个句子仍然超长，进一步按Token切分
            if self._token_count(sentence) > self.chunk_size:
                result.extend(self._split_by_tokens(sentence))
                current = ''
            else:
                current = sentence
        if current:
            result.append(current)
        return result

    def _split_by_tokens(self, text: str) -> list[str]:
        """
        按照token窗口切分超长文本
        """
        token_ids = self.tokenizer.encode(text=text, add_special_tokens=False)
        result = []
        step = self.chunk_size - self.chunk_overlap
        for start in range(0, len(token_ids), step):
            window = token_ids[start:start + self.chunk_size]
            if not window:
                break
            chunk_text = self.tokenizer.decode(window, skip_special_tokens=True).strip()
            if chunk_text:
                result.append(chunk_text)
            if start + self.chunk_size >= len(token_ids):
                break
        return result

    def _extract_blocks(self, document: ParseDocument) -> list[dict]:
        """
        根据文档类型提取切分单元，PDF按页处理，其他格式有限按照段落处理
        """
        if document.file_type == 'pdf':
            blocks = []
            for page in document.metadata.get('pages', []):
                page_number = page['page']
                for block in self._split_blocks(page['content']):
                    block['page'] = page_number
                    blocks.append(block)
            return blocks
        blocks = self._split_blocks(document.content)
        # word 的表格已经在Parser中按原始顺序转换为正文文本，因此这里将表格作为完整文本块处理
        return blocks

    def split(self, document: ParseDocument) -> list[ChunkDocument]:
        """
        将一个解析后的文档切分为多个chunk
        """
        if not document.content.strip():
            raise ValueError('不能切分空文档')
        blocks = self._extract_blocks(document)
        if not blocks:
            raise ValueError('文档没有提取到有效切分单元')
        document_id = str(uuid.uuid4())
        chunks = []
        current_text = ""
        current_metadata = []
        def emit_chunk(text: str, metadata: list[dict]):
            text = text.strip()
            if not text:
                return
            index = len(chunks)
            chunks.append(
                ChunkDocument(
                    chunk_id=str(uuid.uuid4()),
                    document_id=document_id,
                    content=text,
                    chunk_index=index,
                    metadata={
                        "source": document.source,
                        "file_type": document.file_type,
                        "headings": list({
                                             (h["level"], h["title"]): h
                                             for item in metadata
                                             for h in item.get("headings", [])
                                         }.values()),
                        "pages": sorted({item["page"] for item in metadata if "page" in item}),
                    },
                )
            )
        for block in blocks:
            block_text = block["content"]
            # 先保证单个块不会超过 Chunk Size
            parts = self._split_long_block(block_text)
            for part in parts:
                candidate = (
                    current_text + "\n\n" + part
                    if current_text else part
                )
                if self._token_count(candidate) <= self.chunk_size:
                    current_text = candidate
                    current_metadata.append(block)
                    continue
                # 当前 Chunk 已满，先输出
                if current_text:
                    emit_chunk(current_text, current_metadata)
                # 使用上一个 Chunk 的尾部 Token 作为 Overlap
                overlap_text = ""
                if self.chunk_overlap > 0 and current_text:
                    token_ids = self.tokenizer.encode(
                        current_text,
                        add_special_tokens=False,
                    )
                    overlap_ids = token_ids[-self.chunk_overlap:]
                    overlap_text = self.tokenizer.decode(overlap_ids, skip_special_tokens=True,).strip()
                current_text = (
                    overlap_text + "\n\n" + part
                    if overlap_text else part
                )
                current_metadata = [block]
        if current_text:
            emit_chunk(current_text, current_metadata)

        return chunks
