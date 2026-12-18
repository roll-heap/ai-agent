from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import Uuid, ForeignKey, String, Text, DateTime, func, UniqueConstraint, CheckConstraint, Integer
from sqlalchemy.orm import Mapped, mapped_column, relationship

from learning_companion.infrastructure.persistence.database.base import Base


class LearningPlan(Base):
    """学习计划"""
    __tablename__ = "lc_learning_plans"
    id:Mapped[UUID]=mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    goal_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False, index=True,)
    user_id:Mapped[UUID] = mapped_column(String(128), nullable=False, index=True)
    title:Mapped[str] = mapped_column(String(200), nullable=False)
    description:Mapped[str|None] = mapped_column(Text, nullable=True)
    created_at:Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at:Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class LearningPlanStage(Base):
    """学习计划阶段"""
    __tablename__ = "lc_learning_plan_stages"
    __table_args__ = (
        UniqueConstraint("plan_id", "stage_order", name="uq_learning_plan_stages_plan_order"),
        CheckConstraint("stage_order>0", name="order_positive")
    )
    id:Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    plan_id:Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False, index=True)
    stage_name:Mapped[str] = mapped_column(String(200), nullable=False)
    learning_content:Mapped[str] = mapped_column(Text, nullable=False)
    expected_outcome:Mapped[str] = mapped_column(Text, nullable=False)
    stage_order:Mapped[int] = mapped_column(Integer, nullable=False)
    created_at:Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
