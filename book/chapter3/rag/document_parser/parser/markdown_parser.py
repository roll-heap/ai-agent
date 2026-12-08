
from pathlib import Path

from book.chapter3.rag.document_parser.base_document_parser import BaseDocumentParser
from book.chapter3.rag.document_parser.models import ParseDocument


class MarkdownParser(BaseDocumentParser):
    """
    Markdown 文档解析器
    提取正文及标题元数据
    """

    document_type = "markdown"

    def parse(self, path: Path) -> ParseDocument:
        content = path.read_text(encoding="utf-8-sig")
        if not content.strip():
            raise ValueError("Markdown 文档没有提取到有效内容")
        headings = []
        in_code_block = False
        code_fence = None
        code_fence_length = 0
        for line_number, line in enumerate(content.splitlines(), start=1):
            stripped = line.strip()
            # 检查代码围栏
            if not in_code_block:
                if stripped.startswith("```") or stripped.startswith("~~~"):
                    in_code_block = True
                    code_fence = stripped[0]
                    code_fence_length = len(stripped) - len(stripped.lstrip(code_fence))
                    continue
            else:
                # 只有匹配的围栏字符且长度不小于开始围栏，才结束代码块
                if (
                    stripped.startswith(code_fence)
                    and len(stripped) >= code_fence_length
                    and stripped.strip(code_fence).strip() == ""
                ):
                    in_code_block = False
                    code_fence = None
                    code_fence_length = 0
                continue
            # 代码块外才识别 Markdown 标题
            if stripped.startswith("#"):
                title = stripped.lstrip("#").strip()
                level = len(stripped) - len(stripped.lstrip("#"))
                if title and level <= 6:
                    headings.append({
                        "level": level,
                        "title": title,
                        "line": line_number,
                    })
        return ParseDocument(
            content=content,
            source=str(path),
            file_type="markdown",
            metadata={
                "headings": headings,
                "heading_count": len(headings),
            },
        )
