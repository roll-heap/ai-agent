from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Index,
    Integer,
    String,
    Text,
    Uuid,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from learn_partner.infrastructure.persistence.database.base import Base


class KnowledgeUploadIntent(Base):
    """知识文档上传意图，协调 OSS 上传、版本提交和失败补偿。"""

    __tablename__ = "lc_knowledge_upload_intents"

    # 约束名称通过 Base 的命名约定生成，需与权威 SQL DDL 保持一致。
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "idempotency_key",
            name="uq_lc_knowledge_upload_intents_user_idempotency",
        ),
        UniqueConstraint(
            "storage_key",
            name="uq_lc_knowledge_upload_intents_storage_key",
        ),
        CheckConstraint("btrim(user_id) <> ''", name="user_nonblank"),
        CheckConstraint("btrim(idempotency_key) <> ''", name="idempotency_nonblank"),
        CheckConstraint(
            "request_fingerprint ~ '^[0-9a-fA-F]{64}$'",
            name="fingerprint",
        ),
        CheckConstraint("btrim(storage_key) <> ''", name="storage_key_nonblank"),
        CheckConstraint("btrim(original_filename) <> ''", name="filename_nonblank"),
        CheckConstraint("btrim(media_type) <> ''", name="media_type_nonblank"),
        CheckConstraint("file_size_bytes > 0", name="file_size"),
        CheckConstraint(
            "checksum_sha256 ~ '^[0-9a-fA-F]{64}$'",
            name="checksum",
        ),
        CheckConstraint(
            "status IN ('initiated', 'uploaded', 'committed', "
            "'cleanup_pending', 'cleaned', 'cleanup_failed')",
            name="status",
        ),
        CheckConstraint("attempt_count BETWEEN 0 AND 8", name="attempt_count"),
        CheckConstraint(
            "(lease_token IS NULL AND lease_expires_at IS NULL) OR "
            "(lease_token IS NOT NULL AND lease_expires_at IS NOT NULL)",
            name="lease_pair",
        ),
        CheckConstraint(
            "status NOT IN ('initiated', 'uploaded') OR "
            "(lease_token IS NOT NULL AND lease_expires_at IS NOT NULL)",
            name="upload_lease",
        ),
        CheckConstraint(
            "(status = 'cleanup_pending' AND next_attempt_at IS NOT NULL) OR "
            "(status <> 'cleanup_pending' AND next_attempt_at IS NULL)",
            name="cleanup_schedule",
        ),
        CheckConstraint(
            "(status = 'committed' AND committed_at IS NOT NULL) OR "
            "(status <> 'committed' AND committed_at IS NULL)",
            name="committed_at",
        ),
        CheckConstraint(
            "(status = 'cleaned' AND cleaned_at IS NOT NULL) OR "
            "(status <> 'cleaned' AND cleaned_at IS NULL)",
            name="cleaned_at",
        ),
        CheckConstraint(
            "status NOT IN ('committed', 'cleaned', 'cleanup_failed') OR "
            "(lease_token IS NULL AND lease_expires_at IS NULL)",
            name="terminal_lease",
        ),
        Index(
            "ix_lc_knowledge_upload_intents_user_created",
            "user_id",
            text("created_at DESC"),
        ),
        Index(
            "ix_lc_knowledge_upload_intents_upload_lease",
            "lease_expires_at",
            "created_at",
            postgresql_where=text("status IN ('initiated', 'uploaded')"),
        ),
        Index(
            "ix_lc_knowledge_upload_intents_cleanup_due",
            "next_attempt_at",
            "created_at",
            postgresql_where=text("status = 'cleanup_pending'"),
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )
    user_id: Mapped[str] = mapped_column(String(128), nullable=False)
    document_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    request_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    storage_key: Mapped[str] = mapped_column(Text, nullable=False)
    original_filename: Mapped[str] = mapped_column(String(512), nullable=False)
    media_type: Mapped[str] = mapped_column(String(128), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    checksum_sha256: Mapped[str] = mapped_column(String(64), nullable=False)

    # 状态流转由 Repository 的条件更新方法维护，不使用 ORM Enum。
    status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="initiated",
        server_default="initiated",
    )

    # 上传请求或补偿 Worker 持有租约期间，所有状态更新都必须校验 token。
    lease_token: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    lease_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    # 仅统计补偿清理任务的领取执行次数，不统计客户端上传请求次数。
    attempt_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
    )
    next_attempt_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    # updated_at 由数据库触发器维护，ORM 不设置 onupdate。
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    committed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    cleaned_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
