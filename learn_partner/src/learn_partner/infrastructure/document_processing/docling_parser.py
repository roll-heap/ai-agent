import json
from pathlib import Path
from typing import Any

from docling.datamodel.base_models import InputFormat, ConversionStatus
from docling.datamodel.pipeline_options import PdfPipelineOptions
from docling.document_converter import DocumentConverter, PdfFormatOption

from learn_partner.infrastructure.document_processing.domain import ParsedDocument, ParsedBlock


class DocumentParsingError(Exception):
    """文档解析异常"""

class DoclingParser:
    """基于docling的文档解析器"""
    # 当前支持的文件扩展名。
    SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".md", ".markdown", ".txt", ".text"}

    def __init__(self) -> None:
        """初始化docling转换器"""
        # PDF 使用专属 Pipeline 配置。
        pdf_pipeline_options = PdfPipelineOptions(
            do_ocr=False,               # 使用 PDF 自带文本层
            do_table_structure=True     # 保留表格结构识别
        )
        # 限制允许处理的文件格式，避免意外解析其他格式
        self.converter = DocumentConverter(
            # Docling 没有单独定义 InputFormat.TXT 枚举，纯文本文件归入了 InputFormat.MD 格式处理
            allowed_formats=[InputFormat.PDF,InputFormat.DOC, InputFormat.DOCX, InputFormat.MD],
            format_options={InputFormat.PDF:PdfFormatOption(pipeline_options=pdf_pipeline_options)}
        )

    def parse(self, file_path:Path) -> ParsedDocument:
        """解析本地文件并转换为项目统一domain"""
        # 1 检验文件
        self._validate_file(file_path)
        # 2 调用docling执行文档解析
        try:
            result = self.converter.convert(file_path)
        except Exception as exc:
            raise DocumentParsingError(f"文档解析失败：{file_path.name}") from exc
        # 3 检查解析结果状态
        if result.status != ConversionStatus.SUCCESS:
            raise DocumentParsingError(f"文档解析失败，状态：{result.status}")
        # 4 获取docling结构化文档
        document = result.document
        # 5 将docling内容转换为项目内部domain
        blocks = self._transfer_to_domain(document)
        # 6. 空文档不进入后续处理流程。
        if not blocks:
            raise DocumentParsingError(f"文档没有提取到有效文本：{file_path.name}")
        # 7. 优先使用文档中的标题，否则使用文件名。
        title = next((block.text for block in blocks if block.block_type=="title"), file_path.stem)
        return ParsedDocument(
            title=title,
            blocks=blocks,
            metadata={
                "source_filename":file_path.name,
                "source_extension":file_path.suffix.lower(),
                "page_count":len(document.pages)
            }
        )

    def _validate_file(self, file_path: Path) -> None:
        """检验文件"""
        if not file_path.exists() or not file_path.is_file():
            raise DocumentParsingError(f"文件不存在：{file_path}")
        if file_path.suffix.lower() not in self.SUPPORTED_EXTENSIONS:
            raise DocumentParsingError(f"文件格式不支持：{file_path.suffix}")

    def _transfer_to_domain(self,document:Any) -> list[ParsedBlock]:
        """遍历 docling 文档，将内容转换为统一的内容块。"""
        blocks:list[ParsedBlock] = []
        # 当前文档的标题层级
        heading_path: list[str] = []
        # 不遍历Group容器，直接处理实际内容
        for item, level in document.iterate_items(with_groups=False):
            # 获取docling的内容标签
            label = item.label.value
            # 获取内容文本
            text = self._obtain_text(item, label)
            # 跳过没有有效文本的内容项。
            if not text.strip():
                continue
            # 处理标题层级。
            if label == "section_header":
                heading_level = int(getattr(item, "level", 1))
                # 回退到当前标题对应的层级
                del heading_path[heading_level - 1:]
                # 添加当前标题
                heading_path.append(text)
            # 提取原文定位信息
            source_locator = self._obtain_source_locator(item)
            # 记录docling的结构信息
            metadata = {
                "docling_label":label,
                "docling_level":level
            }
            # 表格额外记录行列数量
            if label == "table":
                grid = item.data.grid
                metadata["table_rows"] = len(grid)
                metadata["table_columns"] = max((len(row) for row in grid), default=0)
            blocks.append(
                ParsedBlock(
                    block_index=len(blocks),
                    block_type=label,
                    text=text,
                    heading_path=heading_path.copy(),
                    source_locator=source_locator,
                    metadata=metadata,
                )
            )
        return blocks

    def _obtain_text(self, item:Any, label:str) -> str:
        """提取不同类型内容项的文本"""
        # 表格单独处理，避免丢失行列结构
        if label == "table":
            rows=[]
            for row in item.data.grid:
                cells = [self._escape_table_cell(getattr(cell, "text", "")) for cell in row]
                rows.append(" | ".join(cells))
            return "\n".join(rows)
        # 普通文本、标题、列表、代码和公式等内容
        return getattr(item, "text", "") or ""

    @staticmethod
    def _escape_table_cell(value:str) -> str:
        """处理表格单元格中的特殊字符"""
        return str(value).replace("|","\\|").replace("\n"," ").strip()

    @staticmethod
    def _obtain_source_locator(item:Any) -> dict[str, Any]|None:
        """提取docling提供的原文定位信息"""
        locations = []
        for provenance in getattr(item, "prov", []):
            location: dict[str, Any]={"page_no":provenance.page_no}
            # 提取页面坐标
            bbox = getattr(provenance, "bbox", None)
            if bbox is not None:
                location["bbox"] = {
                    "left":bbox.l,
                    "top":bbox.t,
                    "right": bbox.r,
                    "bottom": bbox.b
                }
            # 提取字符范围。
            charspan = getattr(provenance, "charspan", None)
            if charspan is not None:
                location["charspan"] = list(charspan)
            locations.append(location)
            if not locations:
                return None
            return {"locations": locations}



if __name__=="__main__":
    parser = DoclingParser()
    file_path = Path("/Users/wwzhong/Downloads/AI-Agents-in-Depth-zh-CN.pdf")
    result = parser.parse(file_path)
    # 输出文件路径
    output_path = Path("/Users/wwzhong/Downloads/parsed_result.txt")
    # 将 Pydantic 模型序列化为 JSON
    output_path.write_text(json.dumps(result.model_dump(mode="json"), ensure_ascii=False, indent=2,), encoding="utf-8",)
    print(f"解析结果已写入：{output_path}")