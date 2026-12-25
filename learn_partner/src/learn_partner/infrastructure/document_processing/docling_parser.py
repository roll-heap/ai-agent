import json
from collections.abc import Mapping, Sequence
from enum import Enum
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

    # 第一阶段支持的文件格式。
    # TXT 与 Markdown 都使用 Docling 的 InputFormat.MD。
    FORMAT_MAPPING = {
        ".pdf": InputFormat.PDF,
        ".docx": InputFormat.DOCX,
        ".md": InputFormat.MD,
        ".markdown": InputFormat.MD,
        ".txt": InputFormat.MD,
        ".text": InputFormat.MD,
    }

    SUPPORTED_EXTENSIONS = set(FORMAT_MAPPING)

    def __init__(self) -> None:
        """初始化 Docling 转换器。"""

        pdf_pipeline_options = PdfPipelineOptions(
            do_ocr=False,
            do_table_structure=True,
        )

        self.converter = DocumentConverter(
            allowed_formats=list(set(self.FORMAT_MAPPING.values())),
            format_options={
                InputFormat.PDF: PdfFormatOption(
                    pipeline_options=pdf_pipeline_options
                )
            },
        )

    def parse(self, file_path: Path) -> ParsedDocument:
        """解析文件并转换为项目统一领域模型。"""

        self._validate_file(file_path)

        input_format = self.FORMAT_MAPPING[
            file_path.suffix.lower()
        ]

        try:
            result = self.converter.convert(
                file_path,
                raises_on_error=False,
            )
        except Exception as exc:
            raise DocumentParsingError(
                f"文档解析失败：{file_path.name}"
            ) from exc

        # Docling 允许部分成功。
        # 部分页面失败时，仍然保留已经成功解析的内容。
        accepted_statuses = {
            ConversionStatus.SUCCESS,
            ConversionStatus.PARTIAL_SUCCESS,
        }

        if result.status not in accepted_statuses:
            raise DocumentParsingError(
                f"文档解析失败，状态：{result.status}"
            )

        document = result.document

        blocks = self._transfer_to_domain(document)

        if not blocks:
            raise DocumentParsingError(
                f"文档没有提取到有效内容：{file_path.name}"
            )

        title = self._obtain_document_title(
            blocks=blocks,
            file_path=file_path,
        )

        return ParsedDocument(
            title=title,
            blocks=blocks,
            metadata={
                "source_filename": file_path.name,
                "source_extension": file_path.suffix.lower(),
                "input_format": input_format.value,
                "page_count": len(
                    getattr(document, "pages", {}) or {}
                ),
                "conversion_status": result.status.value,
                "conversion_errors": self._serialize_object(
                    getattr(result, "errors", []) or []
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

    def _transfer_to_domain(
        self,
        document: Any,
    ) -> list[ParsedBlock]:
        """将 Docling 文档转换为统一领域模型。"""

        blocks: list[ParsedBlock] = []

        for item, traversal_level in document.iterate_items(
            with_groups=False,
            traverse_pictures=True,
        ):
            label = self._obtain_item_label(item)

            text = self._obtain_text(
                item=item,
                label=label,
            )

            structured_data = self._obtain_structured_data(
                item=item,
                label=label,
            )

            # 只有文本和结构化数据都为空时才跳过。
            # 防止丢失仅包含结构信息的内容项。
            if not text.strip() and not structured_data:
                continue

            metadata = self._obtain_item_metadata(
                item=item,
                label=label,
                traversal_level=traversal_level,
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

    def _obtain_text(
        self,
        item: Any,
        label: str,
    ) -> str:
        """提取内容项的文本表示。"""

        if label == "table":
            return self._obtain_table_text(item)

        # CodeItem 继承 TextItem。
        # orig 是未经处理的原始文本，优先用于保留代码内容。
        if label == "code":
            original_text = getattr(item, "orig", None)

            if original_text is not None:
                return str(original_text)

        text = getattr(item, "text", None)

        if text is None:
            return ""

        return str(text)

    def _obtain_table_text(self, item: Any) -> str:
        """
        获取表格的文本表示。

        该文本仅用于阅读和检索。
        表格原生结构由 structured_data 保存。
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
        """处理表格展示文本中的分隔符。"""

        # 不替换换行，不去除首尾空白。
        return str(value).replace("|", r"\|")

    def _obtain_structured_data(
        self,
        item: Any,
        label: str,
    ) -> dict[str, Any] | None:
        """提取内容项的原生结构化数据。"""

        if label not in {
            "table",
            "code",
            "picture",
        }:
            return None

        # 直接序列化 Docling 原生模型。
        # 不再自行拼装表格 grid，避免丢失原生字段。
        native_item = self._serialize_object(item)

        if not isinstance(native_item, dict):
            raise DocumentParsingError(
                f"无法序列化 Docling 内容项：{label}"
            )

        return {
            "type": label,
            "native_item": native_item,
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
            "docling_item_type": type(item).__name__,
            "docling_traversal_level": self._serialize_object(
                traversal_level
            ),
        }

        # Item 自身层级与 iterate_items 返回的遍历层级
        # 是两个不同概念，分别保留。
        item_level = getattr(item, "level", None)

        if item_level is not None:
            metadata["docling_item_level"] = (
                self._serialize_object(item_level)
            )

        if label == "code":
            code_language = getattr(
                item,
                "code_language",
                None,
            )

            if code_language is not None:
                metadata["code_language"] = (
                    self._serialize_object(code_language)
                )

            formatting = getattr(item, "formatting", None)

            if formatting is not None:
                metadata["formatting"] = (
                    self._serialize_object(formatting)
                )

        if label == "table":
            table_data = getattr(item, "data", None)

            if table_data is not None:
                metadata["table_rows"] = getattr(
                    table_data,
                    "num_rows",
                    0,
                )

                metadata["table_columns"] = getattr(
                    table_data,
                    "num_cols",
                    0,
                )

        return metadata

    @staticmethod
    def _obtain_source_locator(
        item: Any,
    ) -> dict[str, Any] | None:
        """提取内容项的全部原文定位信息。"""

        provenance_list = getattr(item, "prov", None) or []

        if not provenance_list:
            return None

        locations = [
            DoclingParser._serialize_object(provenance)
            for provenance in provenance_list
        ]

        locations = [
            location
            for location in locations
            if isinstance(location, dict)
        ]

        if not locations:
            return None

        return {
            "locations": locations,
        }

    @classmethod
    def _serialize_object(
        cls,
        value: Any,
    ) -> Any:
        """
        将对象转换为 JSON 可序列化的数据。

        优先使用 Pydantic 原生序列化能力，
        不支持的对象明确报错，避免静默丢失结构。
        """

        if value is None:
            return None

        if isinstance(value, (str, int, float, bool)):
            return value

        if isinstance(value, Enum):
            return cls._serialize_object(value.value)

        if isinstance(value, Path):
            return str(value)

        if isinstance(value, Mapping):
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
            except Exception as exc:
                raise DocumentParsingError(
                    f"Docling 对象序列化失败：{type(value).__name__}"
                ) from exc

        raise DocumentParsingError(
            f"不支持的序列化类型：{type(value).__name__}"
        )

    @staticmethod
    def _obtain_document_title(
        blocks: list[ParsedBlock],
        file_path: Path,
    ) -> str:
        """
        提取文档标题。

        只使用 Docling 明确识别的 title 类型。
        不将 section_header 自动认定为文档标题。
        """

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