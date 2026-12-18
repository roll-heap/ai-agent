from datetime import datetime
from datetime import date
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, Uuid, String, Text, Date, DateTime, func
from sqlalchemy.orm import Mapped, mapped_column

from learning_companion.infrastructure.persistence.database.base import Base


class LearningGoal(Base):
    """用户学习目标"""
    __tablename__ = "lc_learning_goals"
    __table_args__ = (
        CheckConstraint(
            "status In ('active', 'completed', 'paused')",
            name = "status_valid"
        ),
    )

    id:Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    user_id:Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    title:Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str|None] = mapped_column(Text, nullable=True)
    target_date:Mapped[date|None] = mapped_column(Date, nullable=True)
    status:Mapped[str] = mapped_column(String(20),nullable=False, default="active", server_default="active")
    created_at:Mapped[datetime] = mapped_column(DateTime(timezone=True),nullable=False, server_default=func.now())
    updated_at:Mapped[datetime] = mapped_column(DateTime(timezone=True),nullable=False, server_default=func.now())