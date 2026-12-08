import re
import uuid
from dataclasses import dataclass, field
from typing import Any

from transformers import AutoTokenizer

from book.chapter3.rag.document_parser.models import ParseDocument
from common.utils import AgentUtils


@dataclass
class ChunkDocument:
    """切分后的文档片段"""
    chunk_id: str
    document_id: str
    content: str
    chunk_index: int
    metadata: dict[str, Any] = field(default_factory=dict)


class DocumentChunker:
    """
    结构感知文档切分器。

    切分策略：
    1. 识别 Markdown 标题、段落、列表、表格和代码块。
    2. 优先保留完整结构单元。
    3. 超长段落优先按句子拆分。
    4. 超长结构单元使用 Token offset 定位原文进行拆分。
    5. 在 Chunk 组合阶段统一处理 Overlap。
    """

    def __init__(
            self,
            model: str = "Qwen/Qwen3-Embedding-4B",
            chunk_size: int = 512,
            chunk_overlap: int = 64,
    ):
        if chunk_size <= 0:
            raise ValueError("chunk_size 必须大于 0")
        if chunk_overlap < 0 or chunk_overlap >= chunk_size:
            raise ValueError("chunk_overlap 必须大于等于 0 且小于 chunk_size")
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        # 使用与 Embedding 模型对应的 Tokenizer
        project_path = AgentUtils.get_project_root(project_name="ai-agent")
        cache_dir = project_path / "cache" / "hugging_face_cache" / model
        cache_dir.mkdir(parents=True, exist_ok=True)
        self.tokenizer = AutoTokenizer.from_pretrained(
            pretrained_model_name_or_path=model,
            revision="main",
            cache_dir=cache_dir,
            local_files_only=True,
        )

    # ============================================================
    # 一、基础 Token 操作
    # ============================================================
    def _token_count(self, text: str) -> int:
        """统计纯文本 Token 数量，不添加特殊 Token。"""
        if not text:
            return 0
        return len(self.tokenizer.encode(text=text, add_special_tokens=False,))

    def _split_by_offsets(self, text: str) -> list[str]:
        """
        根据 Token 的 offset_mapping 切分原始文本。

        不使用 tokenizer.decode() 重建文本，避免原文字符失真。
        这里不处理 Overlap，Overlap 统一由 Chunk 组合阶段处理。
        """
        if not text:
            return []
        if self._token_count(text) <= self.chunk_size:
            return [text]
        # 优先使用 Fast Tokenizer 提供的字符偏移
        try:
            encoding = self.tokenizer(text, add_special_tokens=False, return_offsets_mapping=True,)
            offsets = encoding["offset_mapping"]
            # 过滤无效偏移
            valid_offsets = [(start, end) for start, end in offsets if end > start]
            if not valid_offsets:
                return self._split_by_characters(text)
            result = []
            cursor = 0
            for start in range(0, len(valid_offsets), self.chunk_size,):
                window = valid_offsets[start:start + self.chunk_size]
                if not window:
                    break
                # 使用原文字符位置进行切片
                end = window[-1][1]
                if end <= cursor:
                    continue
                chunk_text = text[cursor:end]
                if chunk_text.strip():
                    result.append(chunk_text)
                cursor = end
            # 保留最后一个 Token 之后可能存在的原文
            if cursor < len(text):
                remaining = text[cursor:]
                if remaining.strip():
                    if result and self._token_count(result[-1] + remaining) <= self.chunk_size:
                        result[-1] += remaining
                    else:
                        result.append(remaining)
            # 检查偏移切分结果
            if result and all(self._token_count(item) <= self.chunk_size for item in result):
                return result
        except (NotImplementedError, ValueError, TypeError):
            # 某些 Tokenizer 不支持 offset_mapping
            pass
        return self._split_by_characters(text)

    def _split_by_characters(self, text: str) -> list[str]:
        """
        Tokenizer 不支持 offset_mapping 时的降级方案。

        通过原文字符切片，并使用 Token 数量控制长度。
        优先在换行、句末标点等自然边界切分。
        """
        result = []
        remaining = text
        while remaining:
            if self._token_count(remaining) <= self.chunk_size:
                result.append(remaining)
                break
            # 二分查找当前允许的最大字符长度
            left = 1
            right = len(remaining)
            best = 0
            while left <= right:
                mid = (left + right) // 2
                if self._token_count(remaining[:mid]) <= self.chunk_size:
                    best = mid
                    left = mid + 1
                else:
                    right = mid - 1
            if best == 0:
                raise ValueError("无法在当前 chunk_size 下切分文本")
            # 尽量向前寻找自然边界，避免从任意字符位置切开
            search_start = max(1, int(best * 0.8))
            boundary = -1
            for match in re.finditer(r"[\n。！？.!?；;，,、 ]", remaining[search_start:best],):
                boundary = search_start + match.end()
            if boundary > 0:
                best = boundary
            chunk_text = remaining[:best]
            if chunk_text.strip():
                result.append(chunk_text)

            remaining = remaining[best:]

        return result

    # ============================================================
    # 二、文档结构识别
    # ============================================================
    @staticmethod
    def _is_heading(line: str):
        """识别 Markdown 标题。"""
        return re.match(r"^ {0,3}(#{1,6})\s+(.+?)\s*#*\s*$", line,)

    @staticmethod
    def _is_list_item(line: str) -> bool:
        """识别 Markdown 列表项。"""
        return bool(re.match(r"^\s*(?:[-*+]|\d+[.)])\s+", line,))

    @staticmethod
    def _is_table_separator(line: str) -> bool:
        """识别 Markdown 表格分隔行。"""
        stripped = line.strip()
        if "|" not in stripped:
            return False
        cells = stripped.strip("|").split("|")
        return bool(cells) and all(re.fullmatch(r"\s*:?-{3,}:?\s*", cell,) for cell in cells)

    @staticmethod
    def _is_table_start(lines: list[str], index: int) -> bool:
        """判断当前位置是否为 Markdown 表格起始位置。"""
        if index + 1 >= len(lines):
            return False
        return "|" in lines[index] and DocumentChunker._is_table_separator(lines[index + 1])

    @staticmethod
    def _is_fence_start(line: str):
        """识别 Markdown 代码块起始围栏。"""
        return re.match(r"^ {0,3}(`{3,}|~{3,})", line,)

    @staticmethod
    def _is_fence_end(line: str, fence_char: str, fence_length: int):
        """判断代码块是否结束。"""
        pattern = (
                r"^ {0,3}"
                + re.escape(fence_char)
                + r"{"
                + str(fence_length)
                + r",}\s*$"
        )
        return bool(re.match(pattern, line))

    def _split_blocks(self, content: str, page: int | None = None,) -> list[dict[str, Any]]:
        """
        将文本解析为结构化 Block。
        Block 类型：
        heading       标题
        paragraph     普通段落
        list_item     列表项
        table         Markdown 表格
        code          代码块
        """
        lines = content.splitlines()
        blocks = []
        heading_stack = []
        index = 0
        def add_block(block_type: str, block_content: str,):
            block_content = block_content.strip()
            if not block_content:
                return
            block = {"type": block_type, "content": block_content, "headings": list(heading_stack),}
            if page is not None:
                block["page"] = page
            blocks.append(block)
        while index < len(lines):
            line = lines[index]
            stripped = line.strip()
            # 跳过空行
            if not stripped:
                index += 1
                continue
            # ----------------------------------------------------
            # 1. Markdown 标题
            # ----------------------------------------------------
            heading = self._is_heading(line)
            if heading:
                level = len(heading.group(1))
                title = heading.group(2).strip()
                heading_stack = [item for item in heading_stack if item["level"] < level]
                heading_stack.append({
                    "level": level,
                    "title": title,
                })
                add_block("heading", title)
                index += 1
                continue
            # ----------------------------------------------------
            # 2. Markdown 代码块
            # ----------------------------------------------------
            fence = self._is_fence_start(line)
            if fence:
                fence_text = [line]
                fence_char = fence.group(1)[0]
                fence_length = len(fence.group(1))
                index += 1
                while index < len(lines):
                    current_line = lines[index]
                    fence_text.append(current_line)
                    if self._is_fence_end(current_line, fence_char, fence_length,):
                        index += 1
                        break
                    index += 1
                add_block("code", "\n".join(fence_text),)
                continue
            # ----------------------------------------------------
            # 3. Markdown 表格
            # ----------------------------------------------------
            if self._is_table_start(lines, index):
                table_lines = []
                while index < len(lines) and lines[index].strip() and "|" in lines[index]:
                    table_lines.append(lines[index])
                    index += 1
                add_block("table", "\n".join(table_lines),)
                continue
            # ----------------------------------------------------
            # 4. Markdown 列表
            # ----------------------------------------------------
            if self._is_list_item(line):
                item_lines = [line]
                index += 1
                # 将列表项的缩进续行归入当前列表项
                while index < len(lines):
                    current_line = lines[index]
                    if not current_line.strip():
                        break
                    if self._is_list_item(current_line):
                        break
                    if current_line.startswith((" ", "\t")):
                        item_lines.append(current_line)
                        index += 1
                        continue
                    break
                add_block("list_item", "\n".join(item_lines),)
                continue
            # ----------------------------------------------------
            # 5. 普通段落
            # ----------------------------------------------------
            paragraph_lines = [line]
            index += 1
            while index < len(lines):
                current_line = lines[index]
                if not current_line.strip():
                    break
                if self._is_heading(current_line):
                    break
                if self._is_fence_start(current_line):
                    break
                if self._is_table_start(lines, index):
                    break
                if self._is_list_item(current_line):
                    break
                paragraph_lines.append(current_line)
                index += 1
            add_block("paragraph", "\n".join(paragraph_lines),)
        return blocks

    # ============================================================
    # 三、结构化 Block 切分
    # ============================================================

    def _split_paragraph(self, text: str) -> list[str]:
        """
        普通段落优先按句子切分。
        单句超长时，再使用 Token offset 切分。
        """
        if self._token_count(text) <= self.chunk_size:
            return [text]
        # 按句末标点拆分，保留原始标点
        sentences = re.split(r"(?<=[。！？.!?；;])", text,)
        result = []
        current = ""
        for sentence in sentences:
            if not sentence:
                continue
            candidate = (current + sentence if current else sentence)
            if self._token_count(candidate) <= self.chunk_size:
                current = candidate
                continue
            if current.strip():
                result.append(current)
            if self._token_count(sentence) > self.chunk_size:
                result.extend(self._split_by_offsets(sentence))
                current = ""
            else:
                current = sentence
        if current.strip():
            result.append(current)
        return result

    def _split_table(self, block: dict) -> list[dict]:
        """
        Markdown 表格按完整数据行切分。
        每个表格片段都尽量保留：
        表头 + 分隔行 + 数据行
        如果单独一行也超长，再降级按 Token offset 切分。
        """
        lines = block["content"].splitlines()
        if len(lines) < 2:
            return self._split_generic_block(block)
        header = lines[0]
        separator = lines[1]
        rows = lines[2:]
        table_prefix = header + "\n" + separator
        # 表头本身超过限制，无法保证表格结构完整
        if self._token_count(table_prefix) >= self.chunk_size:
            return self._split_generic_block(block)
        result = []
        current_rows = []
        for row in rows:
            candidate_rows = current_rows + [row]
            candidate = (table_prefix + "\n" + "\n".join(candidate_rows))
            if self._token_count(candidate) <= self.chunk_size:
                current_rows.append(row)
                continue
            # 输出当前表格片段
            if current_rows:
                result.append({
                    **block,
                    "content": (
                            table_prefix
                            + "\n"
                            + "\n".join(current_rows)
                    ),
                })
                current_rows = []
            # 当前单行是否超过限制
            single_row = table_prefix + "\n" + row
            if self._token_count(single_row) <= self.chunk_size:
                current_rows = [row]
                continue
            # 单行过长，尝试拆分数据行
            row_parts = self._split_by_offsets(row)

            for row_part in row_parts:
                row_content = table_prefix + "\n" + row_part

                if self._token_count(row_content) <= self.chunk_size:
                    result.append({
                        **block,
                        "content": row_content,
                    })
                else:
                    # 表头与单行组合仍超长时，只能保留行片段
                    result.extend(
                        self._create_units(
                            block,
                            self._split_by_offsets(row_part),
                        )
                    )

        if current_rows:
            result.append({
                **block,
                "content": (
                        table_prefix
                        + "\n"
                        + "\n".join(current_rows)
                ),
            })

        return result

    def _split_generic_block(self, block: dict) -> list[dict]:
        """普通结构单元的超长降级处理。"""

        block_type = block["type"]
        text = block["content"]

        if self._token_count(text) <= self.chunk_size:
            return [block]

        if block_type == "paragraph":
            parts = self._split_paragraph(text)

        elif block_type == "list_item":
            parts = self._split_paragraph(text)

        elif block_type == "code":
            # 代码块优先保留整体，超长时才按原文位置拆分
            parts = self._split_by_offsets(text)

        else:
            parts = self._split_by_offsets(text)

        return self._create_units(block, parts)

    @staticmethod
    def _create_units(
            block: dict,
            parts: list[str],
    ) -> list[dict]:
        """将拆分后的文本重新包装为结构单元。"""

        return [
            {
                **block,
                "content": part,
            }
            for part in parts
            if part.strip()
        ]

    def _split_structured_block(
            self,
            block: dict,
    ) -> list[dict]:
        """根据结构类型选择对应的切分策略。"""

        if block["type"] == "table":
            return self._split_table(block)

        return self._split_generic_block(block)

    # ============================================================
    # 四、提取文档 Block
    # ============================================================

    def _extract_blocks(self, document: ParseDocument,) -> list[dict[str, Any]]:
        """
        提取文档结构。
        PDF：按页解析，保留页码。
        其他格式：按正文内容解析。
        注意：Word 如果 Parser 已经将表格转换成普通文本，
        这里无法凭空恢复原始 Word 表格结构。
        """
        if document.file_type == "pdf":
            blocks = []
            for page in document.metadata.get("pages", []):
                page_number = page["page"]
                page_content = page.get("content", "")
                page_blocks = self._split_blocks(page_content, page=page_number,)
                blocks.extend(page_blocks)
            return blocks
        return self._split_blocks(document.content)

    # ============================================================
    # 五、Chunk 组合与 Overlap
    # ============================================================
    @staticmethod
    def _join_units(units: list[dict]) -> str:
        """组合多个结构单元。"""

        return "\n\n".join(
            item["content"].strip()
            for item in units
            if item["content"].strip()
        )

    def _select_overlap(
            self,
            units: list[dict],
    ) -> list[dict]:
        """
        从上一个 Chunk 尾部选择完整结构单元作为 Overlap。

        不从任意 Token 位置截取文本。
        """

        if self.chunk_overlap <= 0 or not units:
            return []

        selected = []

        for unit in reversed(units):
            candidate = [unit] + selected
            candidate_text = self._join_units(candidate)

            if self._token_count(candidate_text) > self.chunk_overlap:
                break

            selected = candidate

        return selected

    @staticmethod
    def _heading_context(unit: dict) -> dict | None:
        """
        为新 Chunk 补充当前章节标题上下文。

        例如 Chunk 从某个二级标题下的段落开始，
        则将所属标题路径补充到 Chunk 正文。
        """

        if unit["type"] == "heading":
            return None

        headings = unit.get("headings", [])

        if not headings:
            return None

        heading_text = "\n".join(
            "#" * item["level"] + " " + item["title"]
            for item in headings
        )

        return {
            "type": "heading_context",
            "content": heading_text,
            "headings": list(headings),
            **(
                {"page": unit["page"]}
                if "page" in unit
                else {}
            ),
        }

    def _build_metadata(
            self,
            document: ParseDocument,
            units: list[dict],
    ) -> dict[str, Any]:
        """根据实际组成 Chunk 的结构单元汇总元数据。"""

        headings = []
        seen_headings = set()
        pages = set()
        block_types = []

        for unit in units:
            for heading in unit.get("headings", []):
                key = (
                    heading["level"],
                    heading["title"],
                )

                if key not in seen_headings:
                    seen_headings.add(key)
                    headings.append(heading)

            if "page" in unit:
                pages.add(unit["page"])

            block_type = unit["type"]

            if block_type not in block_types:
                block_types.append(block_type)

        metadata = {
            "source": document.source,
            "file_type": document.file_type,
            "headings": headings,
            "block_types": block_types,
        }

        if pages:
            metadata["pages"] = sorted(pages)

        return metadata

    def split(self, document: ParseDocument,) -> list[ChunkDocument]:
        """将解析后的文档切分为多个 Chunk。"""
        if not document.content.strip():
            raise ValueError("不能切分空文档")
        blocks = self._extract_blocks(document)
        if not blocks:
            raise ValueError("文档没有提取到有效切分单元")
        # 先将所有 Block 拆分成符合 Chunk Size 的结构单元
        units = []
        for block in blocks:
            units.extend(self._split_structured_block(block))
        if not units:
            raise ValueError("文档没有生成有效切分单元")
        document_id = str(uuid.uuid4())
        chunks = []
        current_units = []
        def emit_chunk(chunk_units: list[dict]):
            """生成最终 Chunk。"""
            content = self._join_units(chunk_units)
            if not content.strip():
                return
            token_count = self._token_count(content)
            if token_count > self.chunk_size:
                raise ValueError(f"Chunk 超出长度限制：{token_count} > {self.chunk_size}")
            index = len(chunks)
            chunks.append(
                ChunkDocument(
                    chunk_id=str(uuid.uuid4()),
                    document_id=document_id,
                    content=content,
                    chunk_index=index,
                    metadata={
                        **self._build_metadata(
                            document,
                            chunk_units,
                        ),
                        "token_count": token_count,
                    },
                )
            )
        for unit in units:
            unit_content = unit["content"].strip()
            if not unit_content:
                continue
            unit_tokens = self._token_count(unit_content)
            # 结构单元拆分后仍然超长，说明切分结果不符合要求
            if unit_tokens > self.chunk_size:
                raise ValueError(f"结构单元仍然超出 Chunk Size：{unit_tokens} > {self.chunk_size}")
            # 新 Chunk 开始时，补充章节标题上下文
            if not current_units:
                heading_context = self._heading_context(unit)
                if heading_context:
                    candidate = self._join_units([heading_context, unit])
                    if self._token_count(candidate) <= self.chunk_size:
                        current_units.append(heading_context)
            candidate_units = current_units + [unit]
            candidate_text = self._join_units(candidate_units)
            # 当前 Chunk 可以继续容纳该结构单元
            if self._token_count(candidate_text) <= self.chunk_size:
                current_units.append(unit)
                continue
            # 当前 Chunk 已满，先输出
            if current_units:
                emit_chunk(current_units)
            # 从上一个 Chunk 尾部选择完整结构单元
            overlap_units = self._select_overlap(current_units)
            candidate_units = overlap_units + [unit]
            candidate_text = self._join_units(candidate_units)
            # Overlap 与新单元组合后超长，则放弃 Overlap
            if self._token_count(candidate_text) > self.chunk_size:
                candidate_units = [unit]
            current_units = candidate_units
        if current_units:
            emit_chunk(current_units)
        return chunks
