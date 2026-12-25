from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ParsedBlock(BaseModel):
    """文档解析后的内容块。"""
    model_config = ConfigDict(extra="forbid")
    # 内容块在文档中的顺序，从 0 开始。
    block_index: int = Field(ge=0)
    # 内容块类型，例如 text、section_header、table、code。保留解析器提供的原始类型，不在此处推断业务类型。
    block_type: str
    # 内容块的文本表示。对表格等结构化内容，该字段仅作为便于阅读和检索的文本表示。
    text: str
    # 内容块所属的标题路径。Parser 阶段不负责推断完整章节关系。
    heading_path: list[str] = Field(default_factory=list)
    # 原文定位信息，例如页码、坐标、字符范围。
    source_locator: dict[str, Any] | None = None
    # 结构化内容，例如表格的行、列和单元格信息。不同类型的内容可以使用不同的数据结构。
    structured_data: dict[str, Any] | None = None
    # 解析器提供的其他元数据。
    metadata: dict[str, Any] = Field(default_factory=dict)


class ParsedDocument(BaseModel):
    """文档解析后的统一结果。"""
    model_config = ConfigDict(extra="forbid")
    # 文档标题。
    title: str
    # 文档包含的内容块。
    blocks: list[ParsedBlock] = Field(default_factory=list)
    # 文档级元数据，例如文件名、格式和页数。
    metadata: dict[str, Any] = Field(default_factory=dict)