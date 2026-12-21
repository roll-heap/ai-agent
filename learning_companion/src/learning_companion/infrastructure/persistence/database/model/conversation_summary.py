from datetime import datetime
from uuid import uuid4
from uuid import UUID

from sqlalchemy import CheckConstraint, UniqueConstraint, Uuid, Integer, DateTime, func, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from learning_companion.infrastructure.persistence.database.base import Base


class ConversationSummary(Base):
    """
    会话当前摘要指针
    """
    __tablename__ = "lc_conversation_summaries"
    __table_args__ = (
        CheckConstraint("current_version > 0", name="ck_lc_conversation_summaries_current_version"),
        UniqueConstraint("conversation_id", name="uq_lc_conversation_summaries_conversation"),
    )
    id:Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    conversation_id:Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    current_version:Mapped[int] = mapped_column(Integer, nullable=False)
    current_version_id:Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at:Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())

class ConversationSummaryVersion(Base):
    """
    不可变的会话摘要历史版本
    """
    __tablename__ = "lc_conversation_summary_versions"
    __table_args__ = (
        UniqueConstraint('summary_id', "version", name="uq_lc_conversation_summary_versions_summary_version"),
        CheckConstraint("version > 0", name="ck_lc_conversation_summary_versions_version"),
        CheckConstraint("jsonb_typeof(summary_content) = 'object'", name="ck_lc_conversation_summary_versions_content_object"),
        CheckConstraint("summary_type IN ('incremental', 'full')", name="summary_type_valid",),
        CheckConstraint("covered_message_count >= 0", name="message_count_nonnegative",),
    )
    id:Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    summary_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False, index=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    summary_content: Mapped[dict] = mapped_column(JSONB, nullable=False)
    summary_type: Mapped[str] = mapped_column(String(20), nullable=False)
    covered_checkpoint_id: Mapped[str] = mapped_column(Text, nullable=False)
    covered_message_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    model_name: Mapped[str] = mapped_column(String(128), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
