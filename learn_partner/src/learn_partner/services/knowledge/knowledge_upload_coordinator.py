
import asyncio
import hashlib
import json
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from typing import Literal
from uuid import UUID, uuid4

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from learn_partner.infrastructure.persistence.database.model import KnowledgeDocumentVersion, KnowledgeUploadIntent
from learn_partner.infrastructure.persistence.repository import KnowledgeUploadIntentRepository, \
    KnowledgeDocumentRepository, KnowledgeAssetRepository
from learn_partner.infrastructure.storage.file_storage import FileStorage, StoredObject
from learn_partner.services.knowledge.knowledge_service import KnowledgeService


# Python 层每次读取临时文件的大小。
# 这不是 OSS Multipart Upload 的分片大小。
UPLOAD_READ_CHUNK_SIZE = 1024 * 1024

# 上传意图的租约时长。
UPLOAD_LEASE_SECONDS = 60

# 上传期间的续租间隔。
UPLOAD_RENEW_INTERVAL_SECONDS = 20

# 当前支持的内容来源类型，与 KnowledgeService 保持一致。
VALID_CONTENT_ORIGINS = {
    "original",
    "user_note",
    "ai_generated",
    "user_confirmed",
}


class UploadCoordinatorError(RuntimeError):
    """上传协调流程基础异常。"""


class UploadIdempotencyConflictError(UploadCoordinatorError):
    """同一个幂等键被用于不同的上传请求。"""


class UploadLeaseLostError(UploadCoordinatorError):
    """上传请求已经失去租约，不能继续提交业务数据。"""


class UploadAlreadyCleaningError(UploadCoordinatorError):
    """上传意图已经进入补偿清理流程。"""


class UploadCommitOutcomeUnknownError(UploadCoordinatorError):
    """数据库提交结果暂时无法确认。"""


@dataclass(frozen=True, slots=True)
class UploadMetadata:
    """临时文件预扫描得到的元数据。"""

    file_size_bytes: int
    checksum_sha256: str


@dataclass(frozen=True, slots=True)
class UploadIntentSnapshot:
    """
    上传意图快照。

    只传递后续流程需要的普通 Python 数据，
    不将已经关闭 Session 的 ORM 对象传递到其他事务。
    """

    id: UUID
    user_id: str
    document_id: UUID
    storage_key: str
    lease_token: UUID | None
    status: str
    request_fingerprint: str


@dataclass(frozen=True, slots=True)
class UploadVersionResult:
    """上传成功后返回的文档版本信息。"""

    version_id: UUID
    document_id: UUID
    version: int
    processing_status: str


@dataclass(frozen=True, slots=True)
class UploadResult:
    """上传协调流程返回结果。"""

    status: Literal["committed", "processing"]
    intent_id: UUID
    version: UploadVersionResult | None = None


class KnowledgeUploadCoordinator:
    """
    知识文档上传协调器。

    负责协调：
    1. 临时文件预扫描。
    2. 上传请求幂等处理。
    3. PostgreSQL T1：创建 UploadIntent。
    4. OSS 流式上传及租约续期。
    5. PostgreSQL T2：创建 DocumentVersion、OutboxEvent，
       并将 UploadIntent 标记为 committed。

    不负责：
    1. HTTP 请求和响应。
    2. 接收上传文件及临时文件创建。
    3. docling 文件解析。
    4. 文档切分和向量化。
    5. OSS SDK 的具体实现。
    6. UploadCompensationWorker 的补偿清理。
    """

    def __init__(
        self,
        *,
        session_factory: async_sessionmaker[AsyncSession],
        file_storage: FileStorage,
        max_upload_size_bytes: int,
        pipeline_version: str
    ) -> None:
        if max_upload_size_bytes <= 0:
            raise ValueError("max_upload_size_bytes 必须大于零")

        normalized_pipeline_version = pipeline_version.strip()
        if not normalized_pipeline_version:
            raise ValueError("pipeline_version 不能为空")

        if len(normalized_pipeline_version) > 64:
            raise ValueError("pipeline_version 不能超过 64 个字符")

        self._session_factory = session_factory
        self._file_storage = file_storage
        self._max_upload_size_bytes = max_upload_size_bytes
        self._pipeline_version = normalized_pipeline_version

    async def upload_document(
        self,
        *,
        document_id: UUID,
        user_id: str,
        idempotency_key: str,
        temp_file_path: Path,
        original_filename: str,
        media_type: str,
        content_origin: str = "original"
    ) -> UploadResult:
        """
        执行完整上传流程。

        temp_file_path 必须是 API 层已经写入磁盘的临时文件。
        本方法不会删除该文件，临时文件生命周期由调用方管理。
        """

        # 统一规范化请求参数，避免空格影响指纹和数据库唯一键。
        user_id = user_id.strip()
        idempotency_key = idempotency_key.strip()
        original_filename = original_filename.strip()
        media_type = media_type.strip()
        self._validate_request(
            user_id=user_id,
            idempotency_key=idempotency_key,
            original_filename=original_filename,
            media_type=media_type,
            content_origin=content_origin
        )
        # 第一次读取：计算文件总大小和 SHA-256。
        metadata = await self._calculate_file_metadata(temp_file_path)
        if metadata.file_size_bytes <= 0:
            raise ValueError("不允许上传空文件")
        if metadata.file_size_bytes > self._max_upload_size_bytes:
            raise ValueError("文件超过最大上传大小限制")
        # 根据请求内容生成稳定指纹。
        request_fingerprint = self._build_request_fingerprint(
            document_id=document_id,
            original_filename=original_filename,
            media_type=media_type,
            metadata=metadata,
            content_origin=content_origin
        )
        # T1：创建上传意图。
        # 如果幂等键已存在，则返回已有意图，不重复创建。
        intent = await self._create_upload_intent(
            user_id=user_id,
            document_id=document_id,
            idempotency_key=idempotency_key,
            request_fingerprint=request_fingerprint,
            original_filename=original_filename,
            media_type=media_type,
            metadata=metadata,
        )
        # 已经提交的请求，直接找回原版本。
        if intent.status == "committed":
            version = await self._find_committed_version(document_id=intent.document_id, storage_key=intent.storage_key)
            if version is None:
                raise UploadCoordinatorError("上传意图已经 committed，但没有找到对应的文档版本")
            return UploadResult(status="committed", intent_id=intent.id, version=version)

        # 已有请求正在处理时，不重复上传。
        # 如果原请求已经崩溃，后续由补偿 Worker 处理过期意图。
        if intent.status in {"initiated", "uploaded"}:
            return UploadResult(status="processing", intent_id=intent.id)
        # 清理中的请求不能复用原 storage_key。
        if intent.status in {"cleanup_pending", "cleaned", "cleanup_failed"}:
            raise UploadAlreadyCleaningError("该上传请求已经进入补偿清理流程，请使用新的幂等键重新上传")
        # 只有本次真正创建的新意图才会返回 new。
        if intent.status != "new":
            raise UploadCoordinatorError(f"不支持的上传意图状态：{intent.status}")
        return await self._upload_and_commit(
            intent=intent,
            temp_file_path=temp_file_path,
            original_filename=original_filename,
            media_type=media_type,
            metadata=metadata,
            content_origin=content_origin
        )

    @staticmethod
    def _validate_request(*, user_id: str, idempotency_key: str, original_filename: str, media_type: str, content_origin: str) -> None:
        """校验上传请求参数。"""
        if not user_id:
            raise ValueError("user_id 不能为空")
        if len(user_id) > 128:
            raise ValueError("user_id 不能超过 128 个字符")
        if not idempotency_key:
            raise ValueError("idempotency_key 不能为空")
        if len(idempotency_key) > 128:
            raise ValueError("idempotency_key 不能超过 128 个字符")
        if not original_filename:
            raise ValueError("original_filename 不能为空")
        if len(original_filename) > 512:
            raise ValueError("original_filename 不能超过 512 个字符")
        if not media_type:
            raise ValueError("media_type 不能为空")
        if len(media_type) > 128:
            raise ValueError("media_type 不能超过 128 个字符")
        if content_origin not in VALID_CONTENT_ORIGINS:
            raise ValueError("不支持的内容来源类型")

    @staticmethod
    async def _calculate_file_metadata(file_path: Path) -> UploadMetadata:
        """
        第一次读取临时文件，计算文件大小和 SHA-256。

        使用 asyncio.to_thread 执行磁盘读取，
        避免同步文件 IO 阻塞 asyncio 事件循环。
        """

        if not file_path.is_file():
            raise FileNotFoundError(f"上传临时文件不存在：{file_path}")

        def scan_file() -> UploadMetadata:
            digest = hashlib.sha256()
            file_size = 0
            with file_path.open("rb") as file:
                while True:
                    chunk = file.read(UPLOAD_READ_CHUNK_SIZE)
                    if not chunk:
                        break
                    file_size += len(chunk)
                    digest.update(chunk)
            return UploadMetadata(
                file_size_bytes=file_size,
                checksum_sha256=digest.hexdigest(),
            )
        return await asyncio.to_thread(scan_file)

    @staticmethod
    def _build_request_fingerprint(*, document_id: UUID, original_filename: str, media_type: str, metadata: UploadMetadata, content_origin: str,) -> str:
        """
        根据上传请求的业务内容生成 SHA-256 指纹。

        不将 pipeline_version 放入指纹：
        Pipeline 版本是服务端处理配置，不是客户端上传内容。
        """
        payload = {
            "document_id": str(document_id),
            "original_filename": original_filename,
            "media_type": media_type,
            "file_size_bytes": metadata.file_size_bytes,
            "checksum_sha256": metadata.checksum_sha256,
            "content_origin": content_origin
        }
        canonical_json = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        return hashlib.sha256(canonical_json.encode("utf-8")).hexdigest()

    async def _create_upload_intent(
        self,
        *,
        user_id: str,
        document_id: UUID,
        idempotency_key: str,
        request_fingerprint: str,
        original_filename: str,
        media_type: str,
        metadata: UploadMetadata
    ) -> UploadIntentSnapshot:
        """
        T1：创建上传意图。

        使用独立 Session 和短事务。

        通过数据库唯一约束处理并发请求：
        即使两个请求同时查询不到记录，也只有一个能成功插入。
        """
        try:
            async with self._session_factory() as session:
                async with session.begin():
                    repository = KnowledgeUploadIntentRepository(session)
                    existing = await repository.get_by_user_and_idempotency_key(user_id, idempotency_key)
                    if existing is not None:
                        self._ensure_same_fingerprint(existing.request_fingerprint, request_fingerprint)
                        return self._to_intent_snapshot(existing)

                    # 上传前先检查文档归属，避免无权用户上传文件到 OSS。
                    document_repository = KnowledgeDocumentRepository(session)
                    asset_repository = KnowledgeAssetRepository(session)
                    document = await document_repository.get_by_id_and_user_id(document_id, user_id,)
                    if document is None:
                        raise ValueError("知识文档不存在或无权访问")
                    asset = await asset_repository.get_by_id_and_user_id(document.asset_id, user_id,)
                    if asset is None:
                        raise ValueError("知识资产不存在或无权访问")
                    if asset.status != "active":
                        raise ValueError("知识资产已归档或不可用")
                    if document.status != "active":
                        raise ValueError("知识文档已归档或不可用")

                    lease_token = uuid4()
                    # storage_key 是业务对象 Key。
                    # OSS 的 storage_prefix 由 AliyunOSSFileStorage 统一添加。
                    storage_key = f"documents/{document_id}/{uuid4().hex}"
                    intent = KnowledgeUploadIntent(
                        user_id=user_id,
                        document_id=document_id,
                        idempotency_key=idempotency_key,
                        request_fingerprint=request_fingerprint,
                        storage_key=storage_key,
                        original_filename=original_filename,
                        media_type=media_type,
                        file_size_bytes=metadata.file_size_bytes,
                        checksum_sha256=metadata.checksum_sha256,
                        status="initiated",
                        lease_token=lease_token,
                        lease_expires_at=func.now() + timedelta(seconds=UPLOAD_LEASE_SECONDS)
                    )
                    await repository.create(intent)

                    snapshot = UploadIntentSnapshot(
                        id=intent.id,
                        user_id=intent.user_id,
                        document_id=intent.document_id,
                        storage_key=intent.storage_key,
                        lease_token=intent.lease_token,
                        status="new",
                    )
                # 退出 session.begin() 时提交 T1。
                return snapshot
        except IntegrityError:
            # 并发请求可能同时通过前面的查询，然后竞争唯一约束。
            # 失败事务结束后，使用新 Session 查询获胜请求创建的记录。
            existing = await self._find_existing_intent(user_id=user_id, idempotency_key=idempotency_key)
            if existing is None:
                # 如果不是幂等键唯一约束冲突，则保留原始数据库异常。
                raise
            self._ensure_same_fingerprint(existing.request_fingerprint, request_fingerprint)
            return existing

    @staticmethod
    def _ensure_same_fingerprint(
        existing_fingerprint: str,
        request_fingerprint: str,
    ) -> None:
        """相同幂等键必须对应相同请求内容。"""

        if existing_fingerprint != request_fingerprint:
            raise UploadIdempotencyConflictError(
                "相同幂等键不能用于不同的上传请求"
            )

    @staticmethod
    def _to_intent_snapshot(intent: KnowledgeUploadIntent,) -> UploadIntentSnapshot:
        """将 ORM 对象转换为普通数据快照。"""

        return UploadIntentSnapshot(
            id=intent.id,
            user_id=intent.user_id,
            document_id=intent.document_id,
            storage_key=intent.storage_key,
            lease_token=intent.lease_token,
            status=intent.status,
            request_fingerprint=intent.request_fingerprint,
        )

    async def _find_existing_intent(self, *, user_id: str, idempotency_key: str,) -> UploadIntentSnapshot | None:
        """在独立 Session 中查询幂等记录。"""
        async with self._session_factory() as session:
            repository = KnowledgeUploadIntentRepository(session)
            intent = await repository.get_by_user_and_idempotency_key(user_id, idempotency_key,)
            if intent is None:
                return None
            return self._to_intent_snapshot(intent)

    async def _upload_and_commit(
        self,
        *,
        intent: UploadIntentSnapshot,
        temp_file_path: Path,
        original_filename: str,
        media_type: str,
        metadata: UploadMetadata,
        content_origin: str,
    ) -> UploadResult:
        """
        执行 OSS 上传、标记 uploaded 和 T2 提交。
        OSS 上传期间使用独立 Session 定期续租。
        """
        if intent.lease_token is None:
            raise UploadLeaseLostError("新建上传意图没有有效的 lease_token")
        # 第二次读取临时文件，执行 OSS 流式上传。
        stored_object = await self._upload_with_lease(
            intent=intent,
            temp_file_path=temp_file_path,
            metadata=metadata,
            media_type=media_type,
        )

        # 防御性检查：存储层返回的数据必须与预扫描结果一致。
        self._validate_stored_object(
            stored_object=stored_object,
            storage_key=intent.storage_key,
            metadata=metadata,
        )

        # OSS 上传成功后，独立事务标记 uploaded。
        await self._mark_uploaded(
            intent_id=intent.id,
            lease_token=intent.lease_token,
        )

        # 在 T2 开始前再次续租。
        # T2 是短事务，不能在持有 UploadIntent 行锁时继续执行心跳更新，
        # 否则心跳 UPDATE 会等待 T2 释放同一行锁。
        await self._renew_upload_lease_once(intent_id=intent.id, lease_token=intent.lease_token)

        # T2：创建版本、Outbox 事件，并提交 UploadIntent。
        version = await self._commit_uploaded_document(
            intent=intent,
            lease_token=intent.lease_token,
            original_filename=original_filename,
            media_type=media_type,
            metadata=metadata,
            content_origin=content_origin,
        )

        return UploadResult(
            status="committed",
            intent_id=intent.id,
            version=version,
        )

    async def _upload_with_lease(self, *, intent: UploadIntentSnapshot, temp_file_path: Path, metadata: UploadMetadata, media_type: str) -> StoredObject:
        """
        上传文件期间持续续租。

        如果续租任务失败，立即取消上传任务。
        如果上传完成，则停止续租并确认续租任务正常退出。
        """
        if intent.lease_token is None:
            raise UploadLeaseLostError("上传租约不存在")
        stop_event = asyncio.Event()
        # 创建上传文件任务，把上传协程包装成后台任务，立即调度执行，但不阻塞当前协程。
        upload_task = asyncio.create_task(
            self._file_storage.upload_stream(
                storage_key=intent.storage_key,
                content=self._read_file_chunks(temp_file_path),
                content_length=metadata.file_size_bytes,
                content_type=media_type,
                checksum_sha256=metadata.checksum_sha256,
            )
        )
        # _renew_upload_lease_loop是一个循环协程：在上传期间周期性续租，直到 stop_event 被设置。它和上传任务并发运行。上传可能很慢，租约可能过期，所以必须一边上传一边续租。
        renewal_task = asyncio.create_task(self._renew_upload_lease_loop(intent_id=intent.id, lease_token=intent.lease_token, stop_event=stop_event))
        try:
            # syncio.wait 等待这两个任务，FIRST_COMPLETED 表示任意一个先完成就返回。返回的 done 是已完成任务的集合，_ 是未完成任务的集合（这里不用）。
            # 设计意图：
            # 正常情况下，upload_task 先完成，续租任务还在循环。
            # 如果 renewal_task 先完成，说明续租循环异常退出，租约可能已经丢了，必须中止上传。
            done, _ = await asyncio.wait({upload_task, renewal_task}, return_when=asyncio.FIRST_COMPLETED)
            # 正常情况下，上传任务先完成。
            # 如果续租任务先结束，说明续租异常或租约已经丢失。
            if renewal_task in done:
                # A. 续租任务抛异常结束
                # await renewal_task 会重新抛出异常。捕获后：
                # 抛 UploadLeaseLostError，把原始异常作为 __cause__ 链上。
                try:
                    await renewal_task
                except Exception as exc:
                    raise UploadLeaseLostError("上传期间续租失败，已停止后续提交") from exc
                # B. 续租任务“正常”结束
                # 按设计，续租循环只有在 stop_event.set() 后才应该正常退出。但此时 stop_event 还没设置，
                # 说明续租任务意外正常结束了，这也是异常情况。
                raise UploadLeaseLostError("上传期间续租任务意外结束")

            # 上传任务先完成，获取上传结果。如果上传本身失败，异常会向上抛出。
            stored_object = await upload_task
            # 停止续租，并等待正在执行的续租操作结束。
            stop_event.set()
            try:
                await renewal_task
            except Exception as exc:
                raise UploadLeaseLostError("上传完成时无法确认租约仍然有效") from exc
            return stored_object
        finally:
            # 无论成功、异常还是请求取消，都停止续租。
            stop_event.set()
            # 如果外部请求取消，或者续租先失败，停止上传任务。
            if not upload_task.done():
                upload_task.cancel()

            # 等待两个任务结束，避免遗留后台任务。
            await asyncio.gather(upload_task, renewal_task, return_exceptions=True)


    @staticmethod
    async def _read_file_chunks(file_path: Path):
        """
        第二次读取临时文件。

        每次读取 1 MiB，交给 FileStorage。
        FileStorage 根据整个文件的 content_length 决定简单上传或 Multipart。
        """

        with file_path.open("rb") as file:
            while True:
                chunk = await asyncio.to_thread(file.read, UPLOAD_READ_CHUNK_SIZE)
                if not chunk:
                    break
                yield chunk

    async def _renew_upload_lease_loop(self, *, intent_id: UUID, lease_token: UUID, stop_event: asyncio.Event) -> None:
        """
        上传期间定期续租。
        每次续租使用独立 Session 和短事务。
        """
        while True:
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=UPLOAD_RENEW_INTERVAL_SECONDS)
                # 收到停止信号，正常退出。
                return
            except asyncio.TimeoutError:
                pass
            try:
                await self._renew_upload_lease_once(intent_id=intent_id, lease_token=lease_token)
            except Exception as exc:
                # 无法确认租约仍然有效时，采取保守策略。
                # 上层会停止 OSS 上传，不继续提交业务数据。
                raise UploadLeaseLostError("上传租约续期失败") from exc

    async def _renew_upload_lease_once(self, *, intent_id: UUID, lease_token: UUID,) -> None:
        """使用独立事务续租一次。"""
        async with self._session_factory() as session:
            async with session.begin():
                repository = KnowledgeUploadIntentRepository(session)
                renewed = await repository.renew_upload_lease(intent_id, lease_token, UPLOAD_LEASE_SECONDS)

                if renewed is None:
                    raise UploadLeaseLostError("上传意图不存在、租约已过期或 Token 不匹配")

    async def _mark_uploaded(self, *, intent_id: UUID, lease_token: UUID,) -> None:
        """OSS 上传成功后将意图状态更新为 uploaded。"""

        async with self._session_factory() as session:
            async with session.begin():
                repository = KnowledgeUploadIntentRepository(session)

                updated = await repository.mark_uploaded(
                    intent_id,
                    lease_token,
                )

                if updated is None:
                    raise UploadLeaseLostError(
                        "无法将上传意图更新为 uploaded"
                    )

    async def _commit_uploaded_document(
        self,
        *,
        intent: UploadIntentSnapshot,
        lease_token: UUID,
        original_filename: str,
        media_type: str,
        metadata: UploadMetadata,
        content_origin: str,
    ) -> UploadVersionResult:
        """
        T2：原子提交文档版本、Outbox 事件和上传意图状态。

        三项数据共用一个 AsyncSession 和数据库事务。
        """

        try:
            async with self._session_factory() as session:
                async with session.begin():
                    intent_repository = KnowledgeUploadIntentRepository(
                        session
                    )

                    # 首先锁定 UploadIntent。
                    # 补偿 Worker 也需要竞争该记录，确保只有一方能推进状态。
                    locked_intent = await intent_repository.lock_by_id(
                        intent.id
                    )

                    if locked_intent is None:
                        raise UploadLeaseLostError(
                            "上传意图不存在"
                        )

                    if (
                        locked_intent.status != "uploaded"
                        or locked_intent.lease_token != lease_token
                    ):
                        raise UploadLeaseLostError(
                            "上传意图状态或租约 Token 不匹配"
                        )

                    # KnowledgeService 使用当前 T2 Session。
                    # 它只执行业务操作和 flush，不提交事务。
                    knowledge_service = KnowledgeService(session)

                    version = (
                        await knowledge_service.create_document_version_from_upload(
                            document_id=intent.document_id,
                            user_id=intent.user_id,
                            original_filename=original_filename,
                            media_type=media_type,
                            file_size_bytes=metadata.file_size_bytes,
                            checksum_sha256=metadata.checksum_sha256,
                            storage_provider=self._file_storage.storage_provider,
                            storage_key=intent.storage_key,
                            pipeline_version=self._pipeline_version,
                            content_origin=content_origin,
                        )
                    )

                    # 与版本和 Outbox 事件处于同一个事务。
                    # 如果条件更新失败，整个 T2 必须回滚。
                    committed = await intent_repository.mark_committed(
                        intent.id,
                        lease_token,
                    )

                    if committed is None:
                        raise UploadLeaseLostError(
                            "上传租约已经失效，不能提交文档版本"
                        )

                    # 只提取普通字段，避免将 ORM 对象带出 Session。
                    result = UploadVersionResult(
                        version_id=version.id,
                        document_id=version.document_id,
                        version=version.version,
                        processing_status=version.processing_status,
                    )

                # 退出 session.begin() 后，T2 已经提交。
                return result

        except UploadLeaseLostError:
            raise

        except Exception as original_error:
            # 包括提交阶段异常。
            # 不能直接认定事务失败，也不能直接删除 OSS 对象。
            resolved = await self._resolve_commit_result(
                intent_id=intent.id,
                document_id=intent.document_id,
                storage_key=intent.storage_key,
            )

            if resolved is not None:
                return resolved

            # 数据库查询成功且确认尚未 committed：
            # 保留原始异常，后续由补偿 Worker 清理。
            raise original_error

    async def _resolve_commit_result(
        self,
        *,
        intent_id: UUID,
        document_id: UUID,
        storage_key: str,
    ) -> UploadVersionResult | None:
        """
        使用全新 Session 查询 T2 的最终提交结果。

        返回：
        - UploadIntent 已 committed 且版本存在：返回版本。
        - UploadIntent 尚未 committed：返回 None。
        - 查询数据库失败：抛出结果不确定异常。
        """

        try:
            async with self._session_factory() as session:
                intent_repository = KnowledgeUploadIntentRepository(
                    session
                )

                intent = await intent_repository.get_by_id(intent_id)

                if intent is None:
                    return None

                if intent.status != "committed":
                    return None

                version = await self._query_version_by_storage_key(
                    session=session,
                    document_id=document_id,
                    storage_key=storage_key,
                )

                if version is None:
                    raise UploadCoordinatorError(
                        "UploadIntent 已 committed，但对应 DocumentVersion 不存在"
                    )

                return self._to_version_result(version)

        except UploadCoordinatorError:
            raise

        except Exception as query_error:
            raise UploadCommitOutcomeUnknownError(
                "T2 提交结果无法确认，不能删除 OSS 对象"
            ) from query_error

    async def _find_committed_version(self, *, document_id: UUID, storage_key: str) -> UploadVersionResult | None:
        """根据文档 ID 和 storage_key 找回已提交的版本。"""
        try:
            async with self._session_factory() as session:
                version = await self._query_version_by_storage_key(session=session, document_id=document_id, storage_key=storage_key)
                if version is None:
                    return None
                return self._to_version_result(version)
        except Exception as exc:
            raise UploadCommitOutcomeUnknownError("查询已提交的文档版本失败") from exc

    @staticmethod
    async def _query_version_by_storage_key(*, session: AsyncSession, document_id: UUID, storage_key: str) -> KnowledgeDocumentVersion | None:
        """
        按 document_id 和 storage_key 查询版本。

        当前 Repository 没有对应查询方法，因此在协调器中使用
        SQLAlchemy SELECT，不假设 Repository 已实现该接口。
        """

        statement = select(KnowledgeDocumentVersion).where(
            KnowledgeDocumentVersion.document_id == document_id,
            KnowledgeDocumentVersion.storage_key == storage_key,
        )

        result = await session.execute(statement)
        return result.scalar_one_or_none()

    @staticmethod
    def _to_version_result(
        version: KnowledgeDocumentVersion,
    ) -> UploadVersionResult:
        """将 ORM 版本对象转换为普通返回数据。"""

        return UploadVersionResult(
            version_id=version.id,
            document_id=version.document_id,
            version=version.version,
            processing_status=version.processing_status,
        )

    @staticmethod
    def _validate_stored_object(*, stored_object: StoredObject, storage_key: str, metadata: UploadMetadata,) -> None:
        """校验存储层返回的对象信息。"""
        if stored_object.storage_key != storage_key:
            raise UploadCoordinatorError("存储层返回的 storage_key 与上传意图不一致")
        if stored_object.file_size_bytes != metadata.file_size_bytes:
            raise UploadCoordinatorError("OSS 实际文件大小与预扫描结果不一致")
        if stored_object.checksum_sha256.lower() != metadata.checksum_sha256.lower():
            raise UploadCoordinatorError("OSS 实际文件 SHA-256 与预扫描结果不一致")
