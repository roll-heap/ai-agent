from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (CheckConstraint, UniqueConstraint, Index, Uuid, String, Integer, DateTime, Text, func, text)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from learn_partner.infrastructure.persistence.database.base import Base


class OutboxEvent(Base):
    """
    Transactional Outbox 事件模型
    """

    __tablename__ = "lc_outbox_events"

    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_lc_outbox_events_idempotency_key"),
        CheckConstraint("btrim(idempotency_key) <> ''", name="idempotency_nonblank"),
        CheckConstraint(""" event_type IN ( 'memory.index.upsert', 'memory.index.delete', 'knowledge.document.process' ) """, name="event_type"),
        CheckConstraint("aggregate_type IN ('memory', 'knowledge_document')", name="aggregate_type"),
        CheckConstraint(""" ( event_type LIKE 'memory.%' AND aggregate_type = 'memory' ) OR ( event_type LIKE 'knowledge.%' AND aggregate_type = 'knowledge_document' ) """, name="event_aggregate_match"),
        CheckConstraint("aggregate_version > 0", name="aggregate_version"),
        CheckConstraint("jsonb_typeof(event_payload) = 'object'", name="payload_object"),
        CheckConstraint(""" status IN ( 'pending', 'processing', 'completed', 'failed', 'superseded' ) """, name="status"),
        CheckConstraint("attempt_count BETWEEN 0 AND 8", name="attempt_count"),
        CheckConstraint(""" ( status = 'processing' AND locked_until IS NOT NULL AND lease_token IS NOT NULL AND worker_id IS NOT NULL AND btrim(worker_id) <> '' ) OR ( status <> 'processing' AND locked_until IS NULL AND lease_token IS NULL AND worker_id IS NULL ) """, name="lease_state"),
        CheckConstraint(""" ( status = 'completed' AND completed_at IS NOT NULL ) OR ( status <> 'completed' AND completed_at IS NULL ) """, name="completed_at"),
        Index("ix_lc_outbox_events_pending_available", "available_at", "created_at", postgresql_where=text("status = 'pending'")),
        Index("ix_lc_outbox_events_processing_lease", "locked_until", postgresql_where=text("status = 'processing'")),
        Index("ix_lc_outbox_events_aggregate_channel_version", "aggregate_type", "aggregate_id", "event_type", "aggregate_version", "created_at", postgresql_where=text("status IN ('pending', 'processing', 'failed')")),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    aggregate_type: Mapped[str] = mapped_column(String(64), nullable=False)
    aggregate_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    aggregate_version: Mapped[int] = mapped_column(Integer, nullable=False)
    event_payload: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb"))
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending", server_default="pending")
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    available_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    lease_token: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    worker_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)