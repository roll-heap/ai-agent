from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import ARRAY, CheckConstraint, DateTime, Index, Integer, String, Text, Uuid, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from learn_partner.infrastructure.persistence.database.base import Base


class Tool(Base):
    """数据库中的 Agent 工具定义。"""

    __tablename__ = "lc_tools"

    __table_args__ = (
        UniqueConstraint("name", name="uq_lc_tools_name"),
        CheckConstraint("btrim(name) <> ''", name="name_nonblank"),
        CheckConstraint("name ~ '^[a-z][a-z0-9_]*$'", name="name_format"),
        CheckConstraint("btrim(summary) <> ''", name="summary_nonblank"),
        CheckConstraint("btrim(description) <> ''", name="description_nonblank"),
        CheckConstraint("btrim(category) <> ''", name="category_nonblank"),
        CheckConstraint("jsonb_typeof(input_schema) = 'object' AND input_schema->>'type' = 'object'", name="input_schema_object"),
        CheckConstraint("executor_type IN ('internal')", name="executor_type"),
        CheckConstraint("jsonb_typeof(executor_config) = 'object'", name="executor_config_object"),
        CheckConstraint("jsonb_typeof(required_permissions) = 'array'", name="required_permissions_array"),
        CheckConstraint("status IN ('active', 'disabled', 'deleted')", name="status"),
        CheckConstraint("version > 0", name="version"),
        CheckConstraint("timeout_seconds BETWEEN 1 AND 300", name="timeout_seconds"),
        Index("ix_lc_tools_category_status", "category", "status"),
        Index("ix_lc_tools_status_updated_at", "status", text("updated_at DESC")),
        Index("ix_lc_tools_keywords", "keywords", postgresql_using="gin"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    keywords: Mapped[list[str]] = mapped_column(ARRAY(String), nullable=False, default=list, server_default=text("ARRAY[]::text[]"))
    input_schema: Mapped[dict] = mapped_column(JSONB, nullable=False)
    executor_type: Mapped[str] = mapped_column(String(32), nullable=False, default="internal", server_default="internal")
    executor_config: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb"))
    required_permissions: Mapped[list] = mapped_column(JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb"))
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active", server_default="active")
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    timeout_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=30, server_default="30")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
