
import json
from pathlib import Path
from typing import Any

from docling.datamodel.base_models import ConversionStatus, InputFormat
from docling.datamodel.pipeline_options import PdfPipelineOptions
from docling.document_converter import DocumentConverter, PdfFormatOption

from learn_partner.infrastructure.document_processing.domain import (
    ParsedBlock,
    ParsedDocument,
)


class DocumentParsingError(Exception):
    """文档解析异常。"""


class DoclingParser:
    """基于 Docling 的通用文档解析器。"""

    SUPPORTED_EXTENSIONS = {
        ".pdf",
        ".docx",
        ".md",
        ".markdown",
        ".txt",
        ".text",
    }

    def __init__(self) -> None:
        """初始化 Docling 转换器。"""

        pdf_pipeline_options = PdfPipelineOptions(
            do_ocr=False,
            do_table_structure=True,
        )

        self.converter = DocumentConverter(
            allowed_formats=[
                InputFormat.PDF,
                InputFormat.DOC,
                InputFormat.DOCX,
                InputFormat.MD,
            ],
            format_options={
                InputFormat.PDF: PdfFormatOption(
                    pipeline_options=pdf_pipeline_options
                )
            },
        )

    def parse(self, file_path: Path) -> ParsedDocument:
        """解析文件并转换为项目统一领域模型。"""

        self._validate_file(file_path)

        try:
            result = self.converter.convert(file_path)
        except Exception as exc:
            raise DocumentParsingError(
                f"文档解析失败：{file_path.name}"
            ) from exc

        if result.status != ConversionStatus.SUCCESS:
            raise DocumentParsingError(
                f"文档解析失败，状态：{result.status}"
            )

        document = result.document

        blocks = self._transfer_to_domain(document)

        if not blocks:
            raise DocumentParsingError(
                f"文档没有提取到有效文本：{file_path.name}"
            )

        title = self._obtain_document_title(blocks, file_path)

        return ParsedDocument(
            title=title,
            blocks=blocks,
            metadata={
                "source_filename": file_path.name,
                "source_extension": file_path.suffix.lower(),
                "page_count": len(
                    getattr(document, "pages", {}) or {}
                ),
            },
        )

    def _validate_file(self, file_path: Path) -> None:
        """校验输入文件。"""

        if not file_path.exists() or not file_path.is_file():
            raise DocumentParsingError(
                f"文件不存在：{file_path}"
            )

        if file_path.suffix.lower() not in self.SUPPORTED_EXTENSIONS:
            raise DocumentParsingError(
                f"文件格式不支持：{file_path.suffix}"
            )

    def _transfer_to_domain(self, document: Any) -> list[ParsedBlock]:
        """将 Docling 文档转换为统一领域模型。"""

        blocks: list[ParsedBlock] = []

        for item, traversal_level in document.iterate_items(
            with_groups=False
        ):
            label = self._obtain_item_label(item)

            text = self._obtain_text(item, label)

            # 空文本内容不进入后续 Chunk 处理。
            if not text.strip():
                continue

            metadata = self._obtain_item_metadata(
                item=item,
                label=label,
                traversal_level=traversal_level,
            )

            structured_data = self._obtain_structured_data(
                item=item,
                label=label,
            )

            source_locator = self._obtain_source_locator(item)

            blocks.append(
                ParsedBlock(
                    block_index=len(blocks),
                    block_type=label,
                    text=text,
                    heading_path=[],
                    source_locator=source_locator,
                    structured_data=structured_data,
                    metadata=metadata,
                )
            )

        return blocks

    @staticmethod
    def _obtain_item_label(item: Any) -> str:
        """获取 Docling 内容项的原始标签。"""

        label = getattr(item, "label", None)

        if label is None:
            return "unknown"

        value = getattr(label, "value", None)

        if value is not None:
            return str(value)

        return str(label)

    def _obtain_text(self, item: Any, label: str) -> str:
        """提取内容项的文本表示。"""

        if label == "table":
            return self._obtain_table_text(item)

        text = getattr(item, "text", None)

        if text is None:
            return ""

        return str(text)

    def _obtain_table_text(self, item: Any) -> str:
        """
        获取表格的文本表示。

        该文本仅用于阅读和检索。
        表格原始结构由 structured_data 单独保存。
        """

        table_data = getattr(item, "data", None)

        if table_data is None:
            return ""

        grid = getattr(table_data, "grid", None) or []

        rows: list[str] = []

        for row in grid:
            cells = [
                self._escape_table_cell(
                    getattr(cell, "text", "") or ""
                )
                for cell in row
            ]

            rows.append(" | ".join(cells))

        return "\n".join(rows)

    @staticmethod
    def _escape_table_cell(value: Any) -> str:
        """将表格单元格转换为兼容文本表示。"""

        return str(value).replace("|", r"\|").replace("\n", " ").strip()

    def _obtain_structured_data(
        self,
        item: Any,
        label: str,
    ) -> dict[str, Any] | None:
        """提取内容项的结构化数据。"""

        if label != "table":
            return None

        table_data = getattr(item, "data", None)

        if table_data is None:
            return None

        grid = getattr(table_data, "grid", None) or []

        rows: list[dict[str, Any]] = []

        for row_index, row in enumerate(grid):
            cells = [
                self._serialize_object(cell)
                for cell in row
            ]

            rows.append(
                {
                    "row_index": row_index,
                    "cells": cells,
                }
            )

        return {
            "type": "table",
            "row_count": len(grid),
            "column_count": max(
                (len(row) for row in grid),
                default=0,
            ),
            "rows": rows,
        }

    def _obtain_item_metadata(
        self,
        item: Any,
        label: str,
        traversal_level: Any,
    ) -> dict[str, Any]:
        """提取 Docling 内容项的元数据。"""

        metadata: dict[str, Any] = {
            "docling_label": label,
            "docling_traversal_level": self._serialize_object(
                traversal_level
            ),
        }

        # Item 自身层级与 iterate_items 返回的遍历层级
        # 是两个不同概念，分别保留。
        item_level = getattr(item, "level", None)

        if item_level is not None:
            metadata["docling_item_level"] = self._serialize_object(
                item_level
            )

        if label == "table":
            structured_data = self._obtain_structured_data(
                item,
                label,
            )

            if structured_data is not None:
                metadata["table_rows"] = structured_data["row_count"]
                metadata["table_columns"] = structured_data[
                    "column_count"
                ]

        return metadata

    @staticmethod
    def _obtain_source_locator(
        item: Any,
    ) -> dict[str, Any] | None:
        """提取内容项的全部原文定位信息。"""

        provenance_list = getattr(item, "prov", None) or []

        if not provenance_list:
            return None

        locations: list[dict[str, Any]] = []

        for provenance in provenance_list:
            location = DoclingParser._serialize_object(
                provenance
            )

            if isinstance(location, dict):
                locations.append(location)

        if not locations:
            return None

        return {
            "locations": locations,
        }

    @classmethod
    def _serialize_object(cls, value: Any) -> Any:
        """
        将 Docling 对象转换为可 JSON 序列化的数据。

        优先使用对象自身提供的序列化接口，
        再处理常见 Python 数据类型。
        """

        if value is None:
            return None

        if isinstance(value, (str, int, float, bool)):
            return value

        if isinstance(value, dict):
            return {
                str(key): cls._serialize_object(item)
                for key, item in value.items()
            }

        if isinstance(value, (list, tuple, set)):
            return [
                cls._serialize_object(item)
                for item in value
            ]

        model_dump = getattr(value, "model_dump", None)

        if callable(model_dump):
            try:
                data = model_dump(mode="json")
                return cls._serialize_object(data)
            except (TypeError, ValueError):
                pass

        to_dict = getattr(value, "to_dict", None)

        if callable(to_dict):
            try:
                data = to_dict()
                return cls._serialize_object(data)
            except (TypeError, ValueError):
                pass

        # 兼容枚举等具有 value 属性的对象。
        enum_value = getattr(value, "value", None)

        if enum_value is not None:
            return cls._serialize_object(enum_value)

        # 最后使用字符串表示，避免将 Docling 内部对象
        # 直接放入领域模型，导致 JSON 序列化失败。
        return str(value)

    @staticmethod
    def _obtain_document_title(
        blocks: list[ParsedBlock],
        file_path: Path,
    ) -> str:
        """提取文档标题。"""

        title_block = next(
            (
                block
                for block in blocks
                if block.block_type == "title"
                and block.text.strip()
            ),
            None,
        )

        if title_block is not None:
            return title_block.text.strip()

        return file_path.stem


if __name__ == "__main__":
    parser = DoclingParser()

    file_path = Path(
        "/Users/wwzhong/code/python/ai-agent/learn_partner/AI-Agents-in-Depth-zh-CN.pdf"
    )

    result = parser.parse(file_path)

    output_path = Path(
        "/Users/wwzhong/code/python/ai-agent/learn_partner/parsed_result.txt"
    )

    output_path.write_text(
        json.dumps(
            result.model_dump(mode="json"),
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    print(f"解析结果已写入：{output_path}")
