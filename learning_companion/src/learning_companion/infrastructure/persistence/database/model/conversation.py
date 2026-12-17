from datetime import datetime
from uuid import uuid4, UUID

from sqlalchemy import CheckConstraint, Uuid, String, func, DateTime
from sqlalchemy.orm import Mapped, mapped_column

from learning_companion.infrastructure.persistence.database.base import Base


class Conversation(Base):
    """用户对话会话"""
    __tablename__ = "conversations"
    __table_args__ = (CheckConstraint(
        "status IN ('active','archived')",
        name="status_valid"
    ),)
    # 会话ID
    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4, )
    # 会话所属用户
    user_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    # langGraph Thread ID
    thread_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False, unique=True, default=uuid4)
    # 会话标题
    title: Mapped[str | None] = mapped_column(String(200), nullable=True)
    # 会话状态 active  archived(归档)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active", server_default="active")
    # 创建时间
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    # 更新时间
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())


