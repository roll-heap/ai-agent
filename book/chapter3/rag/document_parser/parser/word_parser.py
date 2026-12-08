from pathlib import Path

from docx import Document

from book.chapter3.rag.document_parser.base_document_parser import BaseDocumentParser
from book.chapter3.rag.document_parser.models import ParseDocument


class WordParser(BaseDocumentParser):
    """
    word解析器
    """
    document_type = "docx"

    def parse(self, path: Path) -> ParseDocument:
        doc = Document(path)
        contents = []
        paragraphs = []
        for paragraph in doc.paragraphs:
            text = paragraph.text.strip()
            if not text:
                continue

            paragraphs.append({
                "text":text,
                "style":paragraph.style.name
            })
            contents.append(text)
        # 提取表格
        tables = []
        for table_index, table in enumerate(doc.tables):
            rows = []
            for row in table.rows:
                rows.append([cell.text.strip() for cell in row.cells])
            tables.append({
                "table_index":table_index,
                "rows":rows
            })
            # 将表格内容也加入正文，避免只保存咋metadata中
            for row in rows:
                contents.append("|".join(row))
        contents='\n\n'.join(contents)
        if not contents.strip():
            raise ValueError('word文档没有提取到有效内容')
        return ParseDocument(
            content=contents,
            source=str(path),
            file_type="docx",
            metadata={
                "paragraphs": paragraphs,
                "tables": tables,
                "paragraph_count": len(paragraphs),
                "table_count": len(tables),
            }
        )
