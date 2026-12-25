from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, Index, String, Text, Uuid, DateTime, func, text
from sqlalchemy.orm import Mapped, mapped_column

from learn_partner.infrastructure.persistence.database.base import Base


class KnowledgeAsset(Base):
    """知识资产，按用户组织书籍、课程、项目和主题等知识集合。"""

    # 资产是用户知识内容的组织边界；用户归属通过 user_id 显式校验。
    __tablename__ = "lc_knowledge_assets"

    # CHECK 约束和索引应与权威 SQL DDL 保持一致。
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
    # archived 表示停止使用但保留数据；deleting 预留给完整删除流程。
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="active", server_default="active"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    # updated_at 由数据库触发器维护，ORM 不设置 onupdate。
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
