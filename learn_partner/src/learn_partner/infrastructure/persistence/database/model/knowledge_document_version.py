from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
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
from sqlalchemy.orm import Mapped, mapped_column

from learn_partner.infrastructure.persistence.database.base import Base


class KnowledgeDocumentVersion(Base):
    """知识文档不可变内容版本及其异步处理状态。"""

    # 每个版本对应一次完整文件快照；处理过程不依赖其他版本的完成顺序。
    __tablename__ = "lc_knowledge_document_versions"

    # 同一文档内版本号唯一；版本号由持有 Document 行锁的 Service 串行分配。
    __table_args__ = (
        UniqueConstraint(
            "document_id",
            "version",
            name="uq_lc_knowledge_document_versions_document_version",
        ),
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
    # 表示内容性质，而不是文件、URL 或文本等输入方式。
    content_origin: Mapped[str] = mapped_column(
        String(32), nullable=False, default="original", server_default="original"
    )
    # 状态流转：pending → parsing → chunking → ready/failed。
    processing_status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="pending", server_default="pending"
    )
    # 固定本版本使用的处理流水线版本，重试时不隐式切换处理规则。
    pipeline_version: Mapped[str] = mapped_column(String(64), nullable=False)
    processing_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
