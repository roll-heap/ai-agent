import asyncio
import random
from uuid import UUID

from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from learn_partner.infrastructure.persistence.repository import KnowledgeUploadIntentRepository
from learn_partner.infrastructure.storage.file_storage import (
    FileStorage,
    FileStoragePermanentError,
)


class UploadCompensationWorker:
    """扫描过期上传意图并幂等清理 OSS 对象。"""

    LEASE_SECONDS = 60
    LEASE_RENEW_INTERVAL_SECONDS = 20
    BASE_RETRY_SECONDS = 5
    MAX_RETRY_SECONDS = 15 * 60

    def __init__(
        self,
        *,
        session_factory: async_sessionmaker[AsyncSession],
        file_storage: FileStorage,
        batch_size: int = 16,
        concurrency: int = 4,
        poll_interval_seconds: float = 2.0,
    ):
        self.session_factory = session_factory
        self.file_storage = file_storage
        self.batch_size = batch_size
        self.concurrency = concurrency
        self.poll_interval_seconds = poll_interval_seconds
        self._semaphore = asyncio.Semaphore(concurrency)

    async def run_once(self) -> int:
        """在一个短事务中领取过期上传和到期清理任务，提交后再访问 OSS。"""
        async with self.session_factory() as session:
            async with session.begin():
                repository = KnowledgeUploadIntentRepository(session)
                expired = await repository.claim_expired_upload_intents(
                    self.batch_size,
                    self.LEASE_SECONDS,
                )
                due = await repository.claim_due_cleanup_intents(
                    self.batch_size,
                    self.LEASE_SECONDS,
                )

        intents = {intent.id: intent for intent in [*expired, *due]}
        if not intents:
            return 0

        await asyncio.gather(*(self._process(intent) for intent in intents.values()))
        return len(intents)

    async def run_forever(self) -> None:
        """独立 Worker 进程入口；取消任务时保留租约，由后续 Worker 接管。"""
        logger.info("knowledge upload compensation worker started")
        while True:
            try:
                processed = await self.run_once()
                if processed == 0:
                    await asyncio.sleep(self.poll_interval_seconds)
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("knowledge upload compensation polling failed")
                await asyncio.sleep(self.poll_interval_seconds)

    async def _process(self, intent) -> None:
        async with self._semaphore:
            lease_token = intent.lease_token
            if lease_token is None:
                return

            heartbeat = asyncio.create_task(
                self._renew_lease(intent.id, lease_token),
                name=f"upload-cleanup-lease-{intent.id}",
            )
            delete_task: asyncio.Task | None = None
            try:
                delete_task = asyncio.create_task(
                    self.file_storage.delete(storage_key=intent.storage_key),
                    name=f"upload-cleanup-delete-{intent.id}",
                )
                done, _ = await asyncio.wait(
                    {delete_task, heartbeat},
                    return_when=asyncio.FIRST_COMPLETED,
                )
                if heartbeat in done:
                    delete_task.cancel()
                    await asyncio.gather(delete_task, return_exceptions=True)
                    await heartbeat

                await delete_task
                async with self.session_factory() as session:
                    async with session.begin():
                        cleaned = await KnowledgeUploadIntentRepository(session).mark_cleaned(
                            intent.id,
                            lease_token,
                        )
                if cleaned is None:
                    logger.warning(
                        "upload object deleted after cleanup lease was lost",
                        upload_intent_id=str(intent.id),
                    )
                else:
                    logger.info(
                        "knowledge upload compensation completed",
                        upload_intent_id=str(intent.id),
                    )
            except asyncio.CancelledError:
                raise
            except FileStoragePermanentError as exc:
                await self._mark_failed(intent.id, lease_token, exc)
            except Exception as exc:
                await self._schedule_retry(intent.id, lease_token, intent.attempt_count, exc)
            finally:
                if delete_task is not None and not delete_task.done():
                    delete_task.cancel()
                    await asyncio.gather(delete_task, return_exceptions=True)
                heartbeat.cancel()
                await asyncio.gather(heartbeat, return_exceptions=True)

    async def _renew_lease(self, intent_id: UUID, lease_token: UUID) -> None:
        while True:
            await asyncio.sleep(self.LEASE_RENEW_INTERVAL_SECONDS)
            async with self.session_factory() as session:
                async with session.begin():
                    renewed = await KnowledgeUploadIntentRepository(session).renew_cleanup_lease(
                        intent_id,
                        lease_token,
                        self.LEASE_SECONDS,
                    )
            if renewed is None:
                raise RuntimeError(f"上传补偿租约已失效，upload_intent_id={intent_id}")

    async def _mark_failed(
        self,
        intent_id: UUID,
        lease_token: UUID,
        error: Exception,
    ) -> None:
        try:
            async with self.session_factory() as session:
                async with session.begin():
                    updated = await KnowledgeUploadIntentRepository(session).mark_cleanup_failed(
                        intent_id,
                        lease_token,
                        f"{type(error).__name__}: {error}",
                    )
            if updated is not None:
                logger.error(
                    "knowledge upload compensation permanently failed",
                    upload_intent_id=str(intent_id),
                )
        except Exception:
            logger.exception(
                "persist permanent upload compensation failure failed",
                upload_intent_id=str(intent_id),
            )

    async def _schedule_retry(
        self,
        intent_id: UUID,
        lease_token: UUID,
        attempt_count: int,
        error: Exception,
    ) -> None:
        exponent = max(attempt_count - 1, 0)
        upper_bound = min(
            self.BASE_RETRY_SECONDS * (2 ** exponent),
            self.MAX_RETRY_SECONDS,
        )
        # Equal jitter，避免大量补偿任务在同一时刻集中重试。
        retry_delay = random.randint(max(1, upper_bound // 2), upper_bound)
        try:
            async with self.session_factory() as session:
                async with session.begin():
                    updated = await KnowledgeUploadIntentRepository(session).schedule_cleanup_retry(
                        intent_id,
                        lease_token,
                        retry_delay,
                        f"{type(error).__name__}: {error}",
                    )
            if updated is not None:
                logger.warning(
                    "knowledge upload compensation scheduled for retry",
                    upload_intent_id=str(intent_id),
                    retry_delay_seconds=retry_delay,
                    attempt_count=attempt_count,
                )
        except Exception:
            # 数据库不可用时保留当前租约；租约过期后其他 Worker 可重新领取。
            logger.exception(
                "schedule knowledge upload compensation retry failed",
                upload_intent_id=str(intent_id),
            )
