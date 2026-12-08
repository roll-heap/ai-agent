from pathlib import Path

import pymupdf

from book.chapter3.rag.document_parser.base_document_parser import BaseDocumentParser
from book.chapter3.rag.document_parser.models import ParseDocument


class PdfParser(BaseDocumentParser):
    """
    pdf解析器
    """
    document_type = "pdf"

    def parse(self, path: Path) -> ParseDocument:
        """
        解析PDF文件
        """
        pages = []
        metadata = {}
        with pymupdf.open(path) as pdf:
            if pdf.is_encrypted:
                raise ValueError('暂不支持加密PDF')
            if pdf.page_count == 0:
                raise ValueError('PDF 不包含任何页面')
            for page_number, page in enumerate(pdf, start=1):
                text = page.get_text('text')
                if text.strip():
                    pages.append({
                        "page": page_number,
                        "content":text
                    })
            metadata["page_count"] = pdf.page_count
            metadata["pages"] = pages
            context='\n\n'.join(page["content"] for page in pages)
            metadata["title"]=pdf.metadata.get("title") if pdf.metadata else None
            if not context.strip():
                raise ValueError("PDF 未提取到文本，可能是扫描型PDF")
            return ParseDocument(
                content=context,
                source=str(path),
                file_type="pdf",
                metadata=metadata
            )


