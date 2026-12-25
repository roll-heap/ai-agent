from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ParsedBlock(BaseModel):
    """文档解析后的统一内容块。"""
    model_config = ConfigDict(extra="forbid")
    # 内容块在文档中的顺序，从 0 开始。
    block_index: int = Field(ge=0)
    # 原始内容类型，例如 text、section_header、table、code、picture。
    block_type: str
    # 内容的文本表示。对表格等复杂结构，该字段仅作为阅读和检索使用。
    text: str
    # 内容所属的标题路径。Parser 阶段不负责推断完整章节关系。
    heading_path: list[str] = Field(default_factory=list)
    # 原文定位信息，例如页码、坐标、字符范围。
    source_locator: dict[str, Any] | None = None
    # 内容的结构化数据。例如表格原生结构、代码块原始文本、图片信息。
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
    # 文档级元数据，例如文件名、格式、页数和解析状态。
    metadata: dict[str, Any] = Field(default_factory=dict)