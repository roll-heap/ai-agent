from datetime import datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import UniqueConstraint, CheckConstraint, text, Index, Uuid, String, Integer, SmallInteger, DateTime, \
    func, Text, Numeric
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from learning_companion.infrastructure.persistence.database.base import Base


class UserMemory(Base):
    """
    用户长期记忆主表，管理记忆生命周期和当前版本指针
    """
    __tablename__ = "lc_user_memories"

    __table_args__ = (
        UniqueConstraint("user_id", "memory_type", "memory_key", name="uq_lc_user_memories_business_key"),
        CheckConstraint("current_version > 0", name="ck_lc_user_memories_current_version"),
        CheckConstraint("status IN ('active', 'archived', 'deleting')", name="ck_lc_user_memories_status"),
        CheckConstraint("importance BETWEEN 1 AND 5", name="ck_lc_user_memories_importance"),
        CheckConstraint("btrim(memory_type) <> ''", name="ck_lc_user_memories_memory_type_nonblank"),
        CheckConstraint("btrim(memory_key) <> ''", name="ck_lc_user_memories_memory_key_nonblank"),
        Index("ix_lc_user_memories_user_status_updated", "user_id", "status", text("updated_at DESC"))
    )

    id:Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    user_id:Mapped[str] = mapped_column(String(128), nullable=False)
    memory_type: Mapped[str] = mapped_column(String(32), nullable=False)
    memory_key: Mapped[str] = mapped_column(String(128), nullable=False)
    current_version: Mapped[int] = mapped_column(Integer, nullable=False)
    current_version_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active", server_default="active")
    importance: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=3, server_default="3")
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class UserMemoryVersion(Base):
    """用户长期记忆不可变历史版本。"""

    __tablename__ = "lc_user_memory_versions"

    __table_args__ = (
        UniqueConstraint("memory_id", "version", name="uq_lc_user_memory_versions_memory_version"),
        CheckConstraint("version > 0", name="version"),
        CheckConstraint("jsonb_typeof(memory_content) = 'object'", name="content_object"),
        CheckConstraint("source_type IN ('explicit', 'inferred', 'system')", name="source_type"),
        CheckConstraint("confidence BETWEEN 0 AND 1", name="confidence"),
        CheckConstraint("btrim(change_reason) <> ''", name="change_reason_nonblank"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    memory_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    memory_content: Mapped[dict] = mapped_column(JSONB, nullable=False)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False)
    source_conversation_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    source_message_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    confidence: Mapped[Decimal] = mapped_column(Numeric(4, 3), nullable=False)
    evidence: Mapped[list] = mapped_column(JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb"))
    change_reason: Mapped[str] = mapped_column(String(32), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())