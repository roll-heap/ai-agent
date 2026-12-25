from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from learn_partner.infrastructure.persistence.database.base import Base


class KnowledgeAsset(Base):
    """知识资产主表。"""

    __tablename__ = "lc_knowledge_assets"
    __table_args__ = (
        CheckConstraint("asset_type IN ('book', 'course', 'project', 'topic')", name="asset_type"),
        CheckConstraint("status IN ('active', 'archived', 'deleting')", name="status"),
        CheckConstraint("btrim(title) <> ''", name="title_nonblank"),
        Index(
            "ix_lc_knowledge_assets_user_status_updated",
            "user_id",
            "status",
            text("updated_at DESC"),
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[str] = mapped_column(String(128), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    asset_type: Mapped[str] = mapped_column(String(32), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active", server_default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class KnowledgeDocument(Base):
    """知识文档主表，current_version 指向已完成入库的版本。"""

    __tablename__ = "lc_knowledge_documents"
    __table_args__ = (
        CheckConstraint(
            "(current_version IS NULL AND current_version_id IS NULL) OR "
            "(current_version IS NOT NULL AND current_version_id IS NOT NULL AND current_version > 0)",
            name="current_version_pair",
        ),
        CheckConstraint("status IN ('active', 'archived', 'deleting')", name="status"),
        CheckConstraint("btrim(title) <> ''", name="title_nonblank"),
        Index(
            "ix_lc_knowledge_documents_asset_status_updated",
            "asset_id",
            "status",
            text("updated_at DESC"),
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    asset_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    current_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    current_version_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active", server_default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class KnowledgeDocumentVersion(Base):
    """不可变文档版本元数据及入库处理状态。"""

    __tablename__ = "lc_knowledge_document_versions"
    __table_args__ = (
        UniqueConstraint("document_id", "version", name="uq_lc_knowledge_document_versions_document_version"),
        CheckConstraint("version > 0", name="version"),
        CheckConstraint("file_size_bytes >= 0", name="file_size"),
        CheckConstraint("checksum_sha256 ~ '^[0-9a-fA-F]{64}$'", name="checksum"),
        CheckConstraint("btrim(original_filename) <> ''", name="filename_nonblank"),
        CheckConstraint("btrim(media_type) <> ''", name="media_type_nonblank"),
        CheckConstraint("btrim(storage_provider) <> ''", name="storage_provider_nonblank"),
        CheckConstraint("btrim(storage_key) <> ''", name="storage_key_nonblank"),
        CheckConstraint(
            "content_origin IN ('original', 'user_note', 'ai_generated', 'user_confirmed')",
            name="content_origin",
        ),
        CheckConstraint(
            "processing_status IN ('pending', 'parsing', 'chunking', 'ready', 'failed')",
            name="processing_status",
        ),
        CheckConstraint("btrim(pipeline_version) <> ''", name="pipeline_version_nonblank"),
        Index(
            "ix_lc_knowledge_document_versions_document_created",
            "document_id",
            text("created_at DESC"),
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    document_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    original_filename: Mapped[str] = mapped_column(String(512), nullable=False)
    media_type: Mapped[str] = mapped_column(String(128), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    checksum_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    storage_provider: Mapped[str] = mapped_column(String(32), nullable=False)
    storage_key: Mapped[str] = mapped_column(Text, nullable=False)
    content_origin: Mapped[str] = mapped_column(String(32), nullable=False, default="original", server_default="original")
    processing_status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending", server_default="pending")
    pipeline_version: Mapped[str] = mapped_column(String(64), nullable=False)
    processing_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class KnowledgeChunk(Base):
    """知识文档 Chunk，正文及来源元数据以 PostgreSQL 为权威。"""

    __tablename__ = "lc_knowledge_chunks"
    __table_args__ = (
        UniqueConstraint("document_version_id", "chunk_index", name="uq_lc_knowledge_chunks_version_index"),
        CheckConstraint("chunk_index >= 0", name="chunk_index"),
        CheckConstraint("parent_chunk_id IS NULL OR parent_chunk_id <> id", name="parent_not_self"),
        CheckConstraint("content_hash ~ '^[0-9a-fA-F]{64}$'", name="content_hash"),
        CheckConstraint("token_count IS NULL OR token_count >= 0", name="token_count"),
        CheckConstraint("jsonb_typeof(heading_path) = 'array'", name="heading_path_array"),
        CheckConstraint("jsonb_typeof(source_locator) = 'object'", name="source_locator_object"),
        CheckConstraint("jsonb_typeof(chunk_metadata) = 'object'", name="metadata_object"),
        CheckConstraint("btrim(content) <> ''", name="content_nonblank"),
        CheckConstraint("btrim(chunk_type) <> ''", name="type_nonblank"),
        Index("ix_lc_knowledge_chunks_document_version", "document_version_id", "chunk_index"),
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
    heading_path: Mapped[list] = mapped_column(JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb"))
    source_locator: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb"))
    chunk_metadata: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
