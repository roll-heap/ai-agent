from pathlib import Path

from book.chapter3.rag.document_parser.base_document_parser import BaseDocumentParser
from book.chapter3.rag.document_parser.models import ParseDocument


class MarkdownParser(BaseDocumentParser):
    """
    markdown解析器
    """
    document_type = "markdown"
    def parse(self, path: Path) -> ParseDocument:
        content = path.read_text(encoding="utf-8-sig")
        if not content.strip():
            raise ValueError("Markdown 文件内容为空")
        # 提取 Markdown 标题，暂时保留原始正文
        headings = []
        for line_number, line in enumerate(content.splitlines(), start=1,):
            stripped = line.strip()
            if stripped.startswith("#"):
                level = len(stripped) - len(stripped.lstrip("#"))
                if 1 <= level <= 6:
                    title = stripped[level:].strip()
                    if title:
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