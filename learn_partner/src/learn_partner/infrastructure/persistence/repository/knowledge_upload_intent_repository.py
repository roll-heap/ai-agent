from datetime import timedelta
from uuid import UUID

from sqlalchemy import case, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from learn_partner.infrastructure.persistence.database.model import KnowledgeUploadIntent


class KnowledgeUploadIntentRepository:
    """上传意图数据访问层；只执行数据库操作，不管理事务或外部存储。"""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(
        self,
        intent: KnowledgeUploadIntent,
        lease_seconds: int = 60,
    ) -> KnowledgeUploadIntent:
        """创建上传意图并使用数据库时钟初始化租约；不提交事务。"""
        self.session.add(intent)
        await self.session.flush()
        statement = (
            update(KnowledgeUploadIntent)
            .where(KnowledgeUploadIntent.id == intent.id)
            .values(lease_expires_at=func.clock_timestamp() + timedelta(seconds=lease_seconds))
        )
        await self.session.execute(statement)
        await self.session.refresh(intent, attribute_names=["lease_expires_at"])
        return intent

    async def get_by_id(self, intent_id: UUID) -> KnowledgeUploadIntent | None:
        statement = select(KnowledgeUploadIntent).where(KnowledgeUploadIntent.id == intent_id)
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def get_by_user_and_idempotency_key(
        self,
        user_id: str,
        idempotency_key: str,
    ) -> KnowledgeUploadIntent | None:
        statement = select(KnowledgeUploadIntent).where(
            KnowledgeUploadIntent.user_id == user_id,
            KnowledgeUploadIntent.idempotency_key == idempotency_key,
        )
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def lock_by_id(self, intent_id: UUID) -> KnowledgeUploadIntent | None:
        statement = (
            select(KnowledgeUploadIntent)
            .where(KnowledgeUploadIntent.id == intent_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def renew_upload_lease(
        self,
        intent_id: UUID,
        lease_token: UUID,
        lease_seconds: int,
    ) -> KnowledgeUploadIntent | None:
        statement = (
            update(KnowledgeUploadIntent)
            .where(
                KnowledgeUploadIntent.id == intent_id,
                KnowledgeUploadIntent.status.in_(("initiated", "uploaded")),
                KnowledgeUploadIntent.lease_token == lease_token,
                KnowledgeUploadIntent.lease_expires_at > func.clock_timestamp(),
            )
            .values(lease_expires_at=func.clock_timestamp() + timedelta(seconds=lease_seconds))
            .returning(KnowledgeUploadIntent)
        )
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def mark_uploaded(
        self,
        intent_id: UUID,
        lease_token: UUID,
    ) -> KnowledgeUploadIntent | None:
        statement = (
            update(KnowledgeUploadIntent)
            .where(
                KnowledgeUploadIntent.id == intent_id,
                KnowledgeUploadIntent.status == "initiated",
                KnowledgeUploadIntent.lease_token == lease_token,
                KnowledgeUploadIntent.lease_expires_at > func.clock_timestamp(),
            )
            .values(status="uploaded")
            .returning(KnowledgeUploadIntent)
        )
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def mark_committed(
        self,
        intent_id: UUID,
        lease_token: UUID,
    ) -> KnowledgeUploadIntent | None:
        """必须与 DocumentVersion 和 OutboxEvent 写入共用同一事务。"""
        statement = (
            update(KnowledgeUploadIntent)
            .where(
                KnowledgeUploadIntent.id == intent_id,
                KnowledgeUploadIntent.status == "uploaded",
                KnowledgeUploadIntent.lease_token == lease_token,
                KnowledgeUploadIntent.lease_expires_at > func.clock_timestamp(),
            )
            .values(
                status="committed",
                lease_token=None,
                lease_expires_at=None,
                committed_at=func.clock_timestamp(),
                next_attempt_at=None,
            )
            .returning(KnowledgeUploadIntent)
        )
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def schedule_upload_cleanup(
        self,
        intent_id: UUID,
        lease_token: UUID,
        error: str,
    ) -> KnowledgeUploadIntent | None:
        """当前上传请求主动放弃时立即安排补偿；必须仍持有有效上传租约。"""
        statement = (
            update(KnowledgeUploadIntent)
            .where(
                KnowledgeUploadIntent.id == intent_id,
                KnowledgeUploadIntent.status.in_(("initiated", "uploaded")),
                KnowledgeUploadIntent.lease_token == lease_token,
                KnowledgeUploadIntent.lease_expires_at > func.clock_timestamp(),
            )
            .values(
                status="cleanup_pending",
                lease_token=None,
                lease_expires_at=None,
                next_attempt_at=func.clock_timestamp(),
                last_error=error[:2000],
            )
            .returning(KnowledgeUploadIntent)
        )
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def claim_expired_upload_intents(
        self,
        batch_size: int,
        lease_seconds: int,
    ) -> list[KnowledgeUploadIntent]:
        """原子领取过期上传意图，并直接转为持有补偿租约的 cleanup_pending。"""
        now = func.clock_timestamp()
        candidate_ids = (
            select(KnowledgeUploadIntent.id)
            .where(
                KnowledgeUploadIntent.status.in_(("initiated", "uploaded")),
                KnowledgeUploadIntent.lease_expires_at <= now,
                KnowledgeUploadIntent.attempt_count < 8,
            )
            .order_by(KnowledgeUploadIntent.lease_expires_at, KnowledgeUploadIntent.created_at)
            .limit(batch_size)
            .with_for_update(skip_locked=True)
            .cte("expired_upload_intents")
        )
        statement = (
            update(KnowledgeUploadIntent)
            .where(KnowledgeUploadIntent.id.in_(select(candidate_ids.c.id)))
            .values(
                status="cleanup_pending",
                lease_token=func.gen_random_uuid(),
                lease_expires_at=now + timedelta(seconds=lease_seconds),
                attempt_count=KnowledgeUploadIntent.attempt_count + 1,
                next_attempt_at=now,
                last_error="upload lease expired",
            )
            .returning(KnowledgeUploadIntent)
        )
        result = await self.session.execute(statement)
        return list(result.scalars().all())

    async def claim_due_cleanup_intents(
        self,
        batch_size: int,
        lease_seconds: int,
    ) -> list[KnowledgeUploadIntent]:
        """原子领取到期清理任务；过期租约可被新 Worker 接管。"""
        now = func.clock_timestamp()
        exhausted_statement = (
            update(KnowledgeUploadIntent)
            .where(
                KnowledgeUploadIntent.status == "cleanup_pending",
                KnowledgeUploadIntent.next_attempt_at <= now,
                KnowledgeUploadIntent.attempt_count >= 8,
                or_(
                    KnowledgeUploadIntent.lease_token.is_(None),
                    KnowledgeUploadIntent.lease_expires_at <= now,
                ),
            )
            .values(
                status="cleanup_failed",
                lease_token=None,
                lease_expires_at=None,
                next_attempt_at=None,
            )
        )
        await self.session.execute(exhausted_statement)

        candidate_ids = (
            select(KnowledgeUploadIntent.id)
            .where(
                KnowledgeUploadIntent.status == "cleanup_pending",
                KnowledgeUploadIntent.next_attempt_at <= now,
                KnowledgeUploadIntent.attempt_count < 8,
                or_(
                    KnowledgeUploadIntent.lease_token.is_(None),
                    KnowledgeUploadIntent.lease_expires_at <= now,
                ),
            )
            .order_by(KnowledgeUploadIntent.next_attempt_at, KnowledgeUploadIntent.created_at)
            .limit(batch_size)
            .with_for_update(skip_locked=True)
            .cte("due_cleanup_intents")
        )
        statement = (
            update(KnowledgeUploadIntent)
            .where(KnowledgeUploadIntent.id.in_(select(candidate_ids.c.id)))
            .values(
                lease_token=func.gen_random_uuid(),
                lease_expires_at=now + timedelta(seconds=lease_seconds),
                attempt_count=KnowledgeUploadIntent.attempt_count + 1,
            )
            .returning(KnowledgeUploadIntent)
        )
        result = await self.session.execute(statement)
        return list(result.scalars().all())

    async def renew_cleanup_lease(
        self,
        intent_id: UUID,
        lease_token: UUID,
        lease_seconds: int,
    ) -> KnowledgeUploadIntent | None:
        statement = (
            update(KnowledgeUploadIntent)
            .where(
                KnowledgeUploadIntent.id == intent_id,
                KnowledgeUploadIntent.status == "cleanup_pending",
                KnowledgeUploadIntent.lease_token == lease_token,
                KnowledgeUploadIntent.lease_expires_at > func.clock_timestamp(),
            )
            .values(lease_expires_at=func.clock_timestamp() + timedelta(seconds=lease_seconds))
            .returning(KnowledgeUploadIntent)
        )
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def mark_cleaned(
        self,
        intent_id: UUID,
        lease_token: UUID,
    ) -> KnowledgeUploadIntent | None:
        statement = (
            update(KnowledgeUploadIntent)
            .where(
                KnowledgeUploadIntent.id == intent_id,
                KnowledgeUploadIntent.status == "cleanup_pending",
                KnowledgeUploadIntent.lease_token == lease_token,
                KnowledgeUploadIntent.lease_expires_at > func.clock_timestamp(),
            )
            .values(
                status="cleaned",
                lease_token=None,
                lease_expires_at=None,
                next_attempt_at=None,
                cleaned_at=func.clock_timestamp(),
                last_error=None,
            )
            .returning(KnowledgeUploadIntent)
        )
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def schedule_cleanup_retry(
        self,
        intent_id: UUID,
        lease_token: UUID,
        retry_delay_seconds: int,
        error: str,
    ) -> KnowledgeUploadIntent | None:
        """临时错误安排重试；达到领取上限后转入 cleanup_failed。"""
        exhausted = KnowledgeUploadIntent.attempt_count >= 8
        statement = (
            update(KnowledgeUploadIntent)
            .where(
                KnowledgeUploadIntent.id == intent_id,
                KnowledgeUploadIntent.status == "cleanup_pending",
                KnowledgeUploadIntent.lease_token == lease_token,
                KnowledgeUploadIntent.lease_expires_at > func.clock_timestamp(),
            )
            .values(
                status=case((exhausted, "cleanup_failed"), else_="cleanup_pending"),
                lease_token=None,
                lease_expires_at=None,
                next_attempt_at=case(
                    (exhausted, None),
                    else_=func.clock_timestamp() + timedelta(seconds=retry_delay_seconds),
                ),
                last_error=error[:2000],
            )
            .returning(KnowledgeUploadIntent)
        )
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def mark_cleanup_failed(
        self,
        intent_id: UUID,
        lease_token: UUID,
        error: str,
    ) -> KnowledgeUploadIntent | None:
        statement = (
            update(KnowledgeUploadIntent)
            .where(
                KnowledgeUploadIntent.id == intent_id,
                KnowledgeUploadIntent.status == "cleanup_pending",
                KnowledgeUploadIntent.lease_token == lease_token,
                KnowledgeUploadIntent.lease_expires_at > func.clock_timestamp(),
            )
            .values(
                status="cleanup_failed",
                lease_token=None,
                lease_expires_at=None,
                next_attempt_at=None,
                last_error=error[:2000],
            )
            .returning(KnowledgeUploadIntent)
        )
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()
