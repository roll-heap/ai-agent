from datetime import timedelta
from uuid import UUID, uuid4

from sqlalchemy import and_, or_, select, update, func
from sqlalchemy.ext.asyncio import AsyncSession

from learn_partner.infrastructure.persistence.database.model import KnowledgeUploadIntent


class KnowledgeUploadIntentRepository:
    """上传意图数据访问层；只执行数据库操作，不管理事务或外部存储。"""

    def __init__(self, session: AsyncSession):
        # 与业务服务共享 Session；事务提交和回滚由上层负责。
        self.session = session

    async def create(self, intent: KnowledgeUploadIntent) -> KnowledgeUploadIntent:
        """创建上传意图并 flush，不提交事务。"""
        self.session.add(intent)
        await self.session.flush()
        return intent

    async def get_by_id(self, intent_id: UUID) -> KnowledgeUploadIntent | None:
        statement = select(KnowledgeUploadIntent).where(
            KnowledgeUploadIntent.id == intent_id
        )
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def get_by_user_and_idempotency_key(
        self,
        user_id: str,
        idempotency_key: str,
    ) -> KnowledgeUploadIntent | None:
        """按用户作用域和幂等键查询上传意图。"""
        statement = select(KnowledgeUploadIntent).where(
            KnowledgeUploadIntent.user_id == user_id,
            KnowledgeUploadIntent.idempotency_key == idempotency_key,
        )
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def lock_by_id(self, intent_id: UUID) -> KnowledgeUploadIntent | None:
        """锁定上传意图行，供需要串行化的业务事务使用。"""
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
        """续租 initiated/uploaded 上传任务；过期租约不能复活。"""
        statement = (
            update(KnowledgeUploadIntent)
            .where(
                KnowledgeUploadIntent.id == intent_id,
                KnowledgeUploadIntent.status.in_(("initiated", "uploaded")),
                KnowledgeUploadIntent.lease_token == lease_token,
                KnowledgeUploadIntent.lease_expires_at > func.now(),
            )
            .values(
                lease_expires_at=func.now() + timedelta(seconds=lease_seconds),
            )
            .returning(KnowledgeUploadIntent)
        )
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def mark_uploaded(
        self,
        intent_id: UUID,
        lease_token: UUID,
    ) -> KnowledgeUploadIntent | None:
        """OSS 上传成功后标记 uploaded，并保留原租约直到 T2 提交。"""
        statement = (
            update(KnowledgeUploadIntent)
            .where(
                KnowledgeUploadIntent.id == intent_id,
                KnowledgeUploadIntent.status == "initiated",
                KnowledgeUploadIntent.lease_token == lease_token,
                KnowledgeUploadIntent.lease_expires_at > func.now(),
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
        """在 T2 事务中提交上传意图；调用方需与版本和 Outbox 写入共用事务。"""
        statement = (
            update(KnowledgeUploadIntent)
            .where(
                KnowledgeUploadIntent.id == intent_id,
                KnowledgeUploadIntent.status == "uploaded",
                KnowledgeUploadIntent.lease_token == lease_token,
                KnowledgeUploadIntent.lease_expires_at > func.now(),
            )
            .values(
                status="committed",
                lease_token=None,
                lease_expires_at=None,
                committed_at=func.now(),
                next_attempt_at=None,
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
        now = func.now()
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
                lease_token=uuid4(),
                lease_expires_at=now + timedelta(seconds=lease_seconds),
                attempt_count=KnowledgeUploadIntent.attempt_count + 1,
                next_attempt_at=now,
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
        now = func.now()

        # 第八次领取后若 Worker 崩溃，租约过期时转为终态，避免任务永久滞留。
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
                lease_token=uuid4(),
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
        """续租清理任务；必须仍处于有效租约内。"""
        statement = (
            update(KnowledgeUploadIntent)
            .where(
                KnowledgeUploadIntent.id == intent_id,
                KnowledgeUploadIntent.status == "cleanup_pending",
                KnowledgeUploadIntent.lease_token == lease_token,
                KnowledgeUploadIntent.lease_expires_at > func.now(),
            )
            .values(
                lease_expires_at=func.now() + timedelta(seconds=lease_seconds),
            )
            .returning(KnowledgeUploadIntent)
        )
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def mark_cleaned(
        self,
        intent_id: UUID,
        lease_token: UUID,
    ) -> KnowledgeUploadIntent | None:
        """OSS 对象确认删除后标记清理完成。"""
        statement = (
            update(KnowledgeUploadIntent)
            .where(
                KnowledgeUploadIntent.id == intent_id,
                KnowledgeUploadIntent.status == "cleanup_pending",
                KnowledgeUploadIntent.lease_token == lease_token,
                KnowledgeUploadIntent.lease_expires_at > func.now(),
            )
            .values(
                status="cleaned",
                lease_token=None,
                lease_expires_at=None,
                next_attempt_at=None,
                cleaned_at=func.now(),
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
        statement = (
            update(KnowledgeUploadIntent)
            .where(
                KnowledgeUploadIntent.id == intent_id,
                KnowledgeUploadIntent.status == "cleanup_pending",
                KnowledgeUploadIntent.lease_token == lease_token,
                KnowledgeUploadIntent.lease_expires_at > func.now(),
            )
            .values(
                status=(
                    "cleanup_failed"
                    if False
                    else KnowledgeUploadIntent.status
                ),
            )
            .returning(KnowledgeUploadIntent)
        )

        # 通过 SQL CASE 在数据库侧判断领取次数，避免应用读取后再更新的竞态。
        from sqlalchemy import case

        statement = (
            update(KnowledgeUploadIntent)
            .where(
                KnowledgeUploadIntent.id == intent_id,
                KnowledgeUploadIntent.status == "cleanup_pending",
                KnowledgeUploadIntent.lease_token == lease_token,
                KnowledgeUploadIntent.lease_expires_at > func.now(),
            )
            .values(
                status=case(
                    (KnowledgeUploadIntent.attempt_count >= 8, "cleanup_failed"),
                    else_="cleanup_pending",
                ),
                lease_token=None,
                lease_expires_at=None,
                next_attempt_at=case(
                    (KnowledgeUploadIntent.attempt_count >= 8, None),
                    else_=func.now() + timedelta(seconds=retry_delay_seconds),
                ),
                last_error=error,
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
        """永久错误或重试耗尽时终止自动清理。"""
        statement = (
            update(KnowledgeUploadIntent)
            .where(
                KnowledgeUploadIntent.id == intent_id,
                KnowledgeUploadIntent.status == "cleanup_pending",
                KnowledgeUploadIntent.lease_token == lease_token,
                KnowledgeUploadIntent.lease_expires_at > func.now(),
            )
            .values(
                status="cleanup_failed",
                lease_token=None,
                lease_expires_at=None,
                next_attempt_at=None,
                last_error=error,
            )
            .returning(KnowledgeUploadIntent)
        )
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()
