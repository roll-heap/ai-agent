from pathlib import Path

import threading
from contextlib import AbstractContextManager
from docling.datamodel.base_models import InputFormat
from docling.datamodel.pipeline_options import PdfPipelineOptions
from docling.document_converter import DocumentConverter, PdfFormatOption

from learning_companion.infrastructure.document_processing.models import ParsedDocument, ParsedBlock


class DoclingDocumentParser:
    """
    基于docling的文档解析器
    docling 负责底层文件解析和结构识别，
    本类负责把 Docling 的结果转换为项目统一的数据结构。
    converter 在应用生命周期内复用，避免重复初始化。

    职责：
        1. 接收本地文件路径。
        2. 使用 Docling 解析文档。
        3. 提取标题、正文、表格等结构。
        4. 保留标题层级。
        5. 保留 PDF 页码和坐标信息。
        6. 返回项目自己的 ParsedDocument。
    """
    SUPPORTED_FORMATS = {".pdf",".docx",".txt",".md"}

    def __init__(self):
        # 第一阶段关闭 OCR。PDF 中的图片文字暂不识别。
        pdf_options = PdfPipelineOptions(do_ocr=False, do_table_structure=True)
        # 只对 PDF 指定专门的 Pipeline 配置。
        self.converter = DocumentConverter(format_options={InputFormat.PDF:PdfFormatOption(pipeline_options=pdf_options)})
        # DocumentConverter在应用级复用，转化过程串行化,使用锁避免多个请求并发操作同一个 Converter。
        self._lock: AbstractContextManager = threading.Lock()

    def _convert_document(self, document, source_format:str) -> ParsedDocument:
        """
        将 DoclingDocument 转换成项目统一结构。
        这里不保留 Docling 原始对象，
        避免后续业务逻辑依赖 Docling 的具体实现。
        :param document:
        :param source_format:
        :return:
        """
        blocks: list[ParsedBlock] = []
        # 记录当前标题路径。遇到新的标题时更新路径，后续正文和表格继承当前标题路径。
        heading_stack: list[str] = []
        for item, _ in document.iterate_items(with_groups=True):
            label = getattr(item.label, "value", str(item.label))
            text = getattr(item, "text", None)
            # 处理标题
            if label in {"title", "section_header"}:
                if not text or not text.strip():
                    continue
                level = getattr(item, "level", 1)
                level = max(int(level or 1), 1)
                # 标题层级变化时，移除同级或更深层级的旧标题。
                heading_stack = heading_stack[:level - 1]
                heading_stack.append(text.strip())
                continue
            # 处理表格
            if label == "table":
                content = item.export_to_markdown(document)
                block_type = "table"
            else:
                if not isinstance(text, str) or not text.strip():
                    continue
                content = text.strip()
                # 将 Docling 的常见内容类型映射为项目内部类型。
                if label in {"code"}:
                    block_type = "code"
                elif label in {"formula"}:
                    block_type = "formula"
                else:
                    block_type = "text"
            source_locator = self._extract_source_locator(item)
            blocks.append(ParsedBlock(block_index=len(blocks), block_type=block_type, content=content, heading_path=list(heading_stack), source_locator=source_locator,))
        title = document.name if getattr(document, "name", None) else ""
        return ParsedDocument(title, source_format, blocks)

    @staticmethod
    def _extract_source_locator(item) -> dict:
        """
        提取原始文档位置。
        对 PDF 等有页面位置信息的内容，保存页码和坐标，供后续知识检索引用。其他格式如果没有位置信息，则返回空字典。
        """
        locator = {}
        provenances = getattr(item, "prov", None) or []
        if not provenances:
            return locator
        provenance = provenances[0]
        page_no = getattr(provenance, "page_no", None)
        bbox = getattr(provenance, "bbox", None)
        if page_no is not None:
            locator["page_no"] = page_no
        if bbox is not None:
            locator["bbox"] = {
                "l": bbox.l,
                "t": bbox.t,
                "r": bbox.r,
                "b": bbox.b,
                "coord_origin": str(getattr(bbox, "coord_origin", ""))
            }
        return locator


    def parse(self, file_path:Path) -> ParsedDocument:
        """
        解析本地文件。
        :param file_path: 已下载到本地的原始文件路径。
        :return: ParsedDocument：项目统一的文档结构。
        """
        if not file_path.exists() or not file_path.is_file():
            raise ValueError("待解析文件不存在")
        extension = file_path.suffix.lower()
        if extension not in self.SUPPORTED_FORMATS:
            raise ValueError("不支持的文件格式")
        # Docling 的转换过程可能涉及较重的 CPU 工作。上层 Service 应在线程池中调用此同步方法。
        with self._lock:
            result = self.converter.convert(str(file_path))
        document = result.document
        return self._convert_document(document=document, source_format=extension.lstrip("."))