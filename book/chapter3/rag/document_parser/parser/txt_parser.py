from pathlib import Path

from book.chapter3.rag.document_parser.base_document_parser import BaseDocumentParser
from book.chapter3.rag.document_parser.models import ParseDocument


class TxtParser(BaseDocumentParser):
    """
    txt解析器
    """
    document_type = "txt"
    def parse(self, path: Path) -> ParseDocument:
        # 优先 UTF-8，兼容部分 Windows 中文文本
        encodings = ["utf-8-sig", "gb18030"]
        content = None
        last_error = None
        for encoding in encodings:
            try:
                content = path.read_text(encoding=encoding)
                break
            except UnicodeDecodeError as exc:
                last_error = exc
        if content is None:
            raise ValueError(f"无法识别文本编码：{last_error}")
        if not content.strip():
            raise ValueError("TXT 文件内容为空")
        return ParseDocument(
            content=content,
            source=str(path),
            file_type="txt",
            metadata={
                "encoding": encoding,
            },
        )