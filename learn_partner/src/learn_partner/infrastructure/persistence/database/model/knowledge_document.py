from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, Index, Integer, String, Uuid, DateTime, func
from sqlalchemy.orm import Mapped, mapped_column

from learn_partner.infrastructure.persistence.database.base import Base


class KnowledgeDocument(Base):
    """知识文档，维护生命周期及当前已完成入库的版本指针。"""

    # 文档通过 asset_id 归属资产；关联完整性由 Service 显式校验。
    __tablename__ = "lc_knowledge_documents"

    # CHECK 仅保证当前版本号与 ID 同时为空或非空，二者对应关系仍由业务层保证。
    __table_args__ = (
        CheckConstraint(
            """
            (current_version IS NULL AND current_version_id IS NULL)
            OR
            (current_version IS NOT NULL AND current_version_id IS NOT NULL AND current_version > 0)
            """,
            name="current_version_pair",
        ),
        CheckConstraint("status IN ('active', 'archived', 'deleting')", name="status"),
        CheckConstraint("btrim(title) <> ''", name="title_nonblank"),
        Index(
            "ix_lc_knowledge_documents_asset_status_updated",
            "asset_id",
            "status",
            "updated_at",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    asset_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    # 当前已成功入库的最高版本，不代表最近创建的版本。
    current_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # 与 current_version 在同一条 UPDATE 中推进，避免指针部分更新。
    current_version_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="active", server_default="active"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
