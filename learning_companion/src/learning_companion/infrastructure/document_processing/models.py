from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class ParsedBlock:
    """
    文档中的一个结构化内容块。
    一个 Block 可以是一段正文、标题、表格、代码等。
    """
    # 当前 Block 在文档中的顺序。
    block_index: int
    # 内容类型，例如 text、table、code、formula。
    block_type: str
    # Block 的实际文本内容。
    content: str
    # 当前内容所属的标题层级，例如：["第一章", "1.1 背景", "1.1.1 目标"]
    heading_path: list[str] = field(default_factory=list)
    # 原始文件中的位置，用于后续回答引用来源。例如 PDF 页码、表格位置、坐标等。
    source_locator: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class ParsedDocument:
    """
    文档解析后的统一结构。

    不直接暴露 Docling 的内部对象，
    避免业务层与具体解析框架产生耦合。
    """
    title: str
    source_format: str
    blocks: list[ParsedBlock]

    def to_dict(self) -> dict[str, Any]:
        """
        转换为可以存储到 PostgreSQL JSONB 字段的结构。
        KnowledgeDocumentVersion.parsed_structure
        使用这个结构保存解析结果。
        """
        return {
            "title": self.title,
            "source_format": self.source_format,
            "blocks": [
                {
                    "block_index": block.block_index,
                    "block_type": block.block_type,
                    "content": block.content,
                    "heading_path": block.heading_path,
                    "source_locator": block.source_locator,
                } for block in self.blocks
            ],
        }