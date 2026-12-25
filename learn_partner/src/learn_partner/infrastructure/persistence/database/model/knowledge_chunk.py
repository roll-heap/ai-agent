from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    Index,
    Integer,
    String,
    Text,
    Uuid,
    DateTime,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from learn_partner.infrastructure.persistence.database.base import Base


class KnowledgeChunk(Base):
    """知识文档切片，保存正文、结构上下文、来源定位和可选 Parent 关系。"""

    # Chunk 属于一个不可变文档版本；索引可按版本整体重建。
    __tablename__ = "lc_knowledge_chunks"

    # chunk_index 在同一版本内唯一；parent_chunk_id 是逻辑关联，不声明数据库外键。
    __table_args__ = (
        UniqueConstraint(
            "document_version_id",
            "chunk_index",
            name="uq_lc_knowledge_chunks_version_index",
        ),
        CheckConstraint("chunk_index >= 0", name="chunk_index"),
        CheckConstraint("parent_chunk_id IS NULL OR parent_chunk_id <> id", name="parent_not_self"),
        CheckConstraint("content_hash ~ '^[0-9a-fA-F]{64}$'", name="content_hash"),
        CheckConstraint("token_count IS NULL OR token_count >= 0", name="token_count"),
        CheckConstraint("jsonb_typeof(heading_path) = 'array'", name="heading_path_array"),
        CheckConstraint("jsonb_typeof(source_locator) = 'object'", name="source_locator_object"),
        CheckConstraint("jsonb_typeof(chunk_metadata) = 'object'", name="metadata_object"),
        CheckConstraint("btrim(content) <> ''", name="content_nonblank"),
        CheckConstraint("btrim(chunk_type) <> ''", name="type_nonblank"),
        Index(
            "ix_lc_knowledge_chunks_document_version",
            "document_version_id",
            "chunk_index",
        ),
        Index(
            "ix_lc_knowledge_chunks_parent",
            "parent_chunk_id",
            postgresql_where=text("parent_chunk_id IS NOT NULL"),
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    document_version_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    parent_chunk_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    token_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    chunk_type: Mapped[str] = mapped_column(String(32), nullable=False)
    # 保存文档层级标题路径，便于检索结果还原上下文。
    heading_path: Mapped[list] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    # 保存页码、段落或坐标等来源定位信息，结构由解析映射层定义。
    source_locator: Mapped[dict] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    # 保存扩展元数据，不直接持久化第三方解析器对象。
    chunk_metadata: Mapped[dict] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
