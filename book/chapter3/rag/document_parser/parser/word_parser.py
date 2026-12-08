
from pathlib import Path

from docx import Document
from docx.text.paragraph import Paragraph
from docx.table import Table

from docx.oxml.text.paragraph import CT_P
from docx.oxml.table import CT_Tbl

from book.chapter3.rag.document_parser.base_document_parser import BaseDocumentParser
from book.chapter3.rag.document_parser.models import ParseDocument


class WordParser(BaseDocumentParser):
    """
    Word 文档解析器
    按照原始 XML 顺序提取段落和表格
    """

    document_type = "docx"

    def parse(self, path: Path) -> ParseDocument:
        doc = Document(path)

        contents = []
        paragraphs = []
        tables = []
        elements = []

        # 遍历 Word 正文中的直接子元素，保留原始顺序
        for child in doc.element.body.iterchildren():

            # 处理段落
            if isinstance(child, CT_P):
                paragraph = Paragraph(child, doc)
                text = paragraph.text.strip()

                if not text:
                    continue

                paragraph_info = {
                    "text": text,
                    "style": paragraph.style.name,
                }

                paragraphs.append(paragraph_info)
                contents.append(text)

                elements.append({
                    "type": "paragraph",
                    **paragraph_info,
                })

            # 处理表格
            elif isinstance(child, CT_Tbl):
                table = Table(child, doc)

                rows = []

                for row in table.rows:
                    rows.append([
                        cell.text.strip()
                        for cell in row.cells
                    ])

                table_info = {
                    "table_index": len(tables),
                    "rows": rows,
                }

                tables.append(table_info)

                # 表格内容也加入正文，供后续 RAG 使用
                table_text = "\n".join(
                    " | ".join(row)
                    for row in rows
                )

                if table_text.strip():
                    contents.append(table_text)

                elements.append({
                    "type": "table",
                    **table_info,
                })

        content = "\n\n".join(contents)

        if not content.strip():
            raise ValueError("Word 文档没有提取到有效内容")

        return ParseDocument(
            content=content,
            source=str(path),
            file_type="docx",
            metadata={
                "paragraphs": paragraphs,
                "tables": tables,
                "elements": elements,
                "paragraph_count": len(paragraphs),
                "table_count": len(tables),
            },
        )
