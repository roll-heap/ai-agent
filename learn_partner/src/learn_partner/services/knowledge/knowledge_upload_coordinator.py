import asyncio
import hashlib
import json
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Protocol
from uuid import UUID, uuid4

from loguru import logger
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from learn_partner.infrastructure.persistence.database.model import KnowledgeUploadIntent
from learn_partner.infrastructure.persistence.repository import (
    KnowledgeAssetRepository,
    KnowledgeDocumentVersionRepository,
    KnowledgeUploadIntentRepository,
)
from learn_partner.infrastructure.storage.file_storage import (
    FileStorage,
    FileTooLargeError,
)
from learn_partner.services.knowledge.knowledge_service import KnowledgeService


READ_CHUNK_SIZE_BYTES = 1024 * 1024
UPLOAD_LEASE_SECONDS = 60
UPLOAD_LEASE_RENEW_INTERVAL_SECONDS = 20
KNOWLEDGE_PIPELINE_VERSION = "knowledge-ingestion-v1"


class UploadFileLike(Protocol):
    """Coordinator 所需的最小异步文件接口，避免业务服务依赖 FastAPI。"""

    filename: str | None
    content_type: str | None

    async def read(self, size: int = -1) -> bytes: ...

    async def seek(self, offset: int) -> object: ...


@dataclass(frozen=True, slots=True)
class UploadOutcome:
    """上传 API 的稳定业务结果。"""

    upload_intent_id: UUID
    status: str
    document_version_id: UUID | None = None
    version: int | None = None
    http_status: int = 202


class UploadConflictError(RuntimeError):
    """幂等键已被不同请求占用，或上传意图已进入不可复用状态。"""


class UploadLeaseLostError(RuntimeError):
    """当前上传请求不再持有有效租约。"""


class UploadRejectedError(ValueError):
    """文档业务状态或上传参数不满足入库要求。"""


class UploadResourceNotFoundError(LookupError):
    """目标文档不存在或当前用户无权访问。"""


class UploadCommitError(RuntimeError):
    """版本与 Outbox 事务明确失败。"""


class UploadCommitOutcomeUnknownError(RuntimeError):
    """数据库提交结果无法确认；必须等待租约和补偿流程收敛。"""

    def __init__(self, upload_intent_id: UUID):
        self.upload_intent_id = upload_intent_id
        super().__init__(f"上传提交结果暂时无法确认，upload_intent_id={upload_intent_id}")


class UploadFileChangedError(RuntimeError):
    """文件在预扫描与正式上传之间发生变化。"""


@dataclass(frozen=True, slots=True)
class _FileMetadata:
    filename: str
    media_type: str
    file_size_bytes: int
    checksum_sha256: str


class KnowledgeUploadCoordinator:
    """协调文件预扫描、上传意图、OSS 上传和 PostgreSQL 版本提交。"""

    def __init__(
        self,
        *,
        session_factory: async_sessionmaker[AsyncSession],
        file_storage: FileStorage,
        max_upload_size_bytes: int,
        pipeline_version: str = KNOWLEDGE_PIPELINE_VERSION,
    ):
        self.session_factory = session_factory
        self.file_storage = file_storage
        self.max_upload_size_bytes = max_upload_size_bytes
        self.pipeline_version = pipeline_version

    async def upload_document_version(
        self,
        *,
        user_id: str,
        document_id: UUID,
        upload_file: UploadFileLike,
        idempotency_key: str,
    ) -> UploadOutcome:
        """完成一次上传；T1、T2 均使用独立 Session 和独立事务。"""
        normalized_user_id = user_id.strip()
        normalized_key = idempotency_key.strip()
        if not normalized_user_id or len(normalized_user_id) > 128:
            raise UploadRejectedError("user_id 不能为空且不能超过 128 个字符")
        if not normalized_key or len(normalized_key) > 128:
            raise UploadRejectedError("Idempotency-Key 不能为空且不能超过 128 个字符")

        metadata = await self._scan_file(upload_file)
        fingerprint = self._request_fingerprint(
            user_id=normalized_user_id,
            document_id=document_id,
            metadata=metadata,
        )
        intent, created = await self._create_or_get_intent(
            user_id=normalized_user_id,
            document_id=document_id,
            idempotency_key=normalized_key,
            request_fingerprint=fingerprint,
            metadata=metadata,
        )
        if not created:
            return await self._existing_outcome(intent, fingerprint)

        lease_token = intent.lease_token
        if lease_token is None:
            raise RuntimeError("新建上传意图缺少租约令牌")

        heartbeat_task = asyncio.create_task(
            self._renew_upload_lease(intent.id, lease_token),
            name=f"knowledge-upload-lease-{intent.id}",
        )
        upload_task: asyncio.Task | None = None
        try:
            upload_task = asyncio.create_task(
                self.file_storage.upload_stream(
                    storage_key=intent.storage_key,
                    content=self._iter_verified_file(upload_file, metadata),
                    content_length=metadata.file_size_bytes,
                    content_type=metadata.media_type,
                    checksum_sha256=metadata.checksum_sha256,
                ),
                name=f"knowledge-upload-oss-{intent.id}",
            )
            done, _ = await asyncio.wait(
                {upload_task, heartbeat_task},
                return_when=asyncio.FIRST_COMPLETED,
            )
            if heartbeat_task in done:
                upload_task.cancel()
                await asyncio.gather(upload_task, return_exceptions=True)
                await heartbeat_task

            stored_object = await upload_task
            if heartbeat_task.done():
                await heartbeat_task
            if (
                stored_object.file_size_bytes != metadata.file_size_bytes
                or stored_object.checksum_sha256 != metadata.checksum_sha256
            ):
                raise UploadFileChangedError("对象存储返回的文件元数据与预扫描结果不一致")

            await self._mark_uploaded(intent.id, lease_token)
            try:
                version = await self._commit_document_version(
                    intent=intent,
                    lease_token=lease_token,
                    metadata=metadata,
                )
                return UploadOutcome(
                    upload_intent_id=intent.id,
                    status="committed",
                    document_version_id=version.id,
                    version=version.version,
                    http_status=201,
                )
            except Exception as exc:
                resolved = await self._resolve_t2_failure(
                    intent=intent,
                    lease_token=lease_token,
                    original_error=exc,
                )
                if resolved is not None:
                    return resolved
                raise AssertionError("T2 failure resolver must return or raise")
        except UploadCommitOutcomeUnknownError:
            # 不确定提交结果时绝不能主动删除 OSS 对象；等待租约过期后按数据库状态补偿。
            raise
        except UploadLeaseLostError:
            # 新租约持有者负责补偿或完成；旧请求不得继续改变状态。
            raise
        except Exception as exc:
            await self._schedule_cleanup(intent.id, lease_token, exc)
            raise
        finally:
            if upload_task is not None and not upload_task.done():
                upload_task.cancel()
                await asyncio.gather(upload_task, return_exceptions=True)
            heartbeat_task.cancel()
            await asyncio.gather(heartbeat_task, return_exceptions=True)

    async def _scan_file(self, upload_file: UploadFileLike) -> _FileMetadata:
        """第一遍读取：校验大小并计算可信文件摘要，之后重置文件指针。"""
        filename = self._normalize_filename(upload_file.filename)
        media_type = (upload_file.content_type or "application/octet-stream").strip()
        if not media_type:
            media_type = "application/octet-stream"
        if len(media_type) > 128:
            raise UploadRejectedError("文件媒体类型不能超过 128 个字符")

        digest = hashlib.sha256()
        file_size = 0
        await upload_file.seek(0)
        try:
            while chunk := await upload_file.read(READ_CHUNK_SIZE_BYTES):
                file_size += len(chunk)
                if file_size > self.max_upload_size_bytes:
                    raise FileTooLargeError(
                        f"文件大小超过限制，最大允许 {self.max_upload_size_bytes} 字节"
                    )
                digest.update(chunk)
        finally:
            await upload_file.seek(0)

        if file_size == 0:
            raise UploadRejectedError("上传文件不能为空")
        return _FileMetadata(
            filename=filename,
            media_type=media_type,
            file_size_bytes=file_size,
            checksum_sha256=digest.hexdigest(),
        )

    async def _iter_verified_file(
        self,
        upload_file: UploadFileLike,
        expected: _FileMetadata,
    ) -> AsyncIterator[bytes]:
        """第二遍读取：边上传边复算大小和 SHA-256，防止预扫描后文件内容变化。"""
        digest = hashlib.sha256()
        file_size = 0
        await upload_file.seek(0)
        while chunk := await upload_file.read(READ_CHUNK_SIZE_BYTES):
            file_size += len(chunk)
            if file_size > self.max_upload_size_bytes:
                raise FileTooLargeError(
                    f"文件大小超过限制，最大允许 {self.max_upload_size_bytes} 字节"
                )
            digest.update(chunk)
            yield chunk

        if file_size != expected.file_size_bytes or digest.hexdigest() != expected.checksum_sha256:
            raise UploadFileChangedError("文件在预扫描与正式上传之间发生变化")

    @staticmethod
    def _normalize_filename(filename: str | None) -> str:
        normalized = (filename or "").replace("\\", "/").rsplit("/", 1)[-1].strip()
        if not normalized:
            raise UploadRejectedError("原始文件名不能为空")
        if len(normalized) > 512:
            raise UploadRejectedError("原始文件名不能超过 512 个字符")
        return normalized

    @staticmethod
    def _request_fingerprint(
        *,
        user_id: str,
        document_id: UUID,
        metadata: _FileMetadata,
    ) -> str:
        payload = {
            "user_id": user_id,
            "document_id": str(document_id),
            "filename": metadata.filename,
            "media_type": metadata.media_type,
            "file_size_bytes": metadata.file_size_bytes,
            "checksum_sha256": metadata.checksum_sha256,
        }
        canonical = json.dumps(
            payload,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
        return hashlib.sha256(canonical).hexdigest()

    async def _create_or_get_intent(
        self,
        *,
        user_id: str,
        document_id: UUID,
        idempotency_key: str,
        request_fingerprint: str,
        metadata: _FileMetadata,
    ) -> tuple[KnowledgeUploadIntent, bool]:
        """T1：独立短事务创建意图；唯一约束负责并发幂等兜底。"""
        try:
            async with self.session_factory() as session:
                async with session.begin():
                    repository = KnowledgeUploadIntentRepository(session)
                    existing = await repository.get_by_user_and_idempotency_key(
                        user_id,
                        idempotency_key,
                    )
                    if existing is not None:
                        return existing, False

                    # T1 先校验文档和资产归属，避免向不存在或已归档资源上传文件；
                    # T2 仍会重新加锁校验，防止预检查后的并发归档。
                    document = await KnowledgeService(session).get_document(document_id, user_id)
                    if document is None:
                        raise UploadResourceNotFoundError("知识文档不存在或无权访问")
                    if document.status != "active":
                        raise UploadConflictError("知识文档已归档或不可用")
                    asset = await KnowledgeAssetRepository(session).get_by_id_and_user_id(
                        document.asset_id,
                        user_id,
                    )
                    if asset is None:
                        raise UploadResourceNotFoundError("知识资产不存在或无权访问")
                    if asset.status != "active":
                        raise UploadConflictError("知识资产已归档或不可用")

                    intent = KnowledgeUploadIntent(
                        id=uuid4(),
                        user_id=user_id,
                        document_id=document_id,
                        idempotency_key=idempotency_key,
                        request_fingerprint=request_fingerprint,
                        storage_key=f"knowledge/{document_id}/{uuid4().hex}",
                        original_filename=metadata.filename,
                        media_type=metadata.media_type,
                        file_size_bytes=metadata.file_size_bytes,
                        checksum_sha256=metadata.checksum_sha256,
                        status="initiated",
                        lease_token=uuid4(),
                        lease_expires_at=datetime.now(timezone.utc)
                        + timedelta(seconds=UPLOAD_LEASE_SECONDS),
                    )
                    await repository.create(intent, lease_seconds=UPLOAD_LEASE_SECONDS)
                    return intent, True
        except IntegrityError:
            # 两个相同幂等请求可能同时通过预查询；唯一约束冲突后用新事务读取赢家记录。
            async with self.session_factory() as session:
                existing = await KnowledgeUploadIntentRepository(session).get_by_user_and_idempotency_key(
                    user_id,
                    idempotency_key,
                )
                if existing is None:
                    raise
                return existing, False

    async def _existing_outcome(
        self,
        intent: KnowledgeUploadIntent,
        expected_fingerprint: str,
    ) -> UploadOutcome:
        if intent.request_fingerprint != expected_fingerprint:
            raise UploadConflictError("幂等键对应的请求内容不一致")

        if intent.status in {"initiated", "uploaded"}:
            return UploadOutcome(
                upload_intent_id=intent.id,
                status=intent.status,
                http_status=202,
            )

        if intent.status == "committed":
            async with self.session_factory() as session:
                version = await KnowledgeDocumentVersionRepository(session).get_by_document_and_storage_key(
                    intent.document_id,
                    intent.storage_key,
                )
            if version is None:
                raise UploadCommitOutcomeUnknownError(intent.id)
            return UploadOutcome(
                upload_intent_id=intent.id,
                status="committed",
                document_version_id=version.id,
                version=version.version,
                http_status=200,
            )

        raise UploadConflictError(
            f"该幂等键对应的上传意图已进入 {intent.status} 状态，请使用新的 Idempotency-Key"
        )

    async def _renew_upload_lease(self, intent_id: UUID, lease_token: UUID) -> None:
        while True:
            await asyncio.sleep(UPLOAD_LEASE_RENEW_INTERVAL_SECONDS)
            async with self.session_factory() as session:
                async with session.begin():
                    renewed = await KnowledgeUploadIntentRepository(session).renew_upload_lease(
                        intent_id,
                        lease_token,
                        UPLOAD_LEASE_SECONDS,
                    )
            if renewed is None:
                raise UploadLeaseLostError(f"上传租约已失效，upload_intent_id={intent_id}")

    async def _mark_uploaded(self, intent_id: UUID, lease_token: UUID) -> None:
        async with self.session_factory() as session:
            async with session.begin():
                updated = await KnowledgeUploadIntentRepository(session).mark_uploaded(
                    intent_id,
                    lease_token,
                )
                if updated is None:
                    raise UploadLeaseLostError(f"无法标记上传完成，upload_intent_id={intent_id}")

    async def _commit_document_version(
        self,
        *,
        intent: KnowledgeUploadIntent,
        lease_token: UUID,
        metadata: _FileMetadata,
    ):
        """T2：版本、Outbox 和 UploadIntent committed 在同一事务提交。"""
        async with self.session_factory() as session:
            async with session.begin():
                service = KnowledgeService(session)
                version = await service.create_document_version_from_upload(
                    document_id=intent.document_id,
                    user_id=intent.user_id,
                    original_filename=metadata.filename,
                    media_type=metadata.media_type,
                    file_size_bytes=metadata.file_size_bytes,
                    checksum_sha256=metadata.checksum_sha256,
                    storage_provider=self.file_storage.storage_provider,
                    storage_key=intent.storage_key,
                    pipeline_version=self.pipeline_version,
                    content_origin="original",
                )
                committed = await KnowledgeUploadIntentRepository(session).mark_committed(
                    intent.id,
                    lease_token,
                )
                if committed is None:
                    raise UploadLeaseLostError(
                        f"上传租约已失效，不能提交文档版本，upload_intent_id={intent.id}"
                    )
                return version

    async def _resolve_t2_failure(
        self,
        *,
        intent: KnowledgeUploadIntent,
        lease_token: UUID,
        original_error: Exception,
    ) -> UploadOutcome | None:
        """使用新 Session 查询 T2 结果，绝不根据客户端异常推断提交是否成功。"""
        try:
            async with self.session_factory() as session:
                current_intent = await KnowledgeUploadIntentRepository(session).get_by_id(intent.id)
                version = await KnowledgeDocumentVersionRepository(session).get_by_document_and_storage_key(
                    intent.document_id,
                    intent.storage_key,
                )
        except Exception as query_error:
            raise UploadCommitOutcomeUnknownError(intent.id) from query_error

        if current_intent is None:
            raise UploadCommitOutcomeUnknownError(intent.id)
        if current_intent.status == "committed":
            if version is None:
                raise UploadCommitOutcomeUnknownError(intent.id)
            return UploadOutcome(
                upload_intent_id=intent.id,
                status="committed",
                document_version_id=version.id,
                version=version.version,
                http_status=200,
            )

        if version is not None:
            # 版本记录存在但意图未 committed，违反 T2 原子性；绝不能删除其 OSS 对象。
            raise UploadCommitOutcomeUnknownError(intent.id)

        if current_intent.status == "uploaded":
            if isinstance(original_error, UploadLeaseLostError):
                raise original_error
            await self._schedule_cleanup(intent.id, lease_token, original_error)
            if isinstance(original_error, ValueError):
                if "不存在或无权访问" in str(original_error):
                    raise UploadResourceNotFoundError(str(original_error)) from original_error
                raise UploadRejectedError(str(original_error)) from original_error
            raise UploadCommitError("文档版本与 Outbox 事务提交失败") from original_error

        raise UploadLeaseLostError(
            f"上传意图已被其他流程接管，upload_intent_id={intent.id}"
        ) from original_error

    async def _schedule_cleanup(
        self,
        intent_id: UUID,
        lease_token: UUID,
        error: BaseException,
    ) -> None:
        """尽力立即安排清理；数据库不可用时保留租约，等待过期扫描接管。"""
        try:
            async with self.session_factory() as session:
                async with session.begin():
                    await KnowledgeUploadIntentRepository(session).schedule_upload_cleanup(
                        intent_id,
                        lease_token,
                        f"{type(error).__name__}: {error}",
                    )
        except Exception:
            logger.exception(
                "schedule knowledge upload compensation failed",
                upload_intent_id=str(intent_id),
            )
