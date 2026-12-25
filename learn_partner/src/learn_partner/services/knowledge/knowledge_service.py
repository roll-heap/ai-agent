from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from learn_partner.infrastructure.persistence.database.model import (
    KnowledgeAsset,
    KnowledgeDocument,
    KnowledgeDocumentVersion,
    OutboxEvent,
)
from learn_partner.infrastructure.persistence.repository import (
    KnowledgeAssetRepository,
    KnowledgeDocumentRepository,
    KnowledgeDocumentVersionRepository,
    OutboxEventRepository,
)


class KnowledgeService:
    """知识库领域服务，负责同步业务规则与同一数据库事务内的业务协调。"""

    VALID_ASSET_TYPES = {"book", "course", "project", "topic"}
    VALID_CONTENT_ORIGINS = {"original", "user_note", "ai_generated", "user_confirmed"}

    # Service 协调业务规则与同一事务内的操作；提交/回滚由调用方负责。
    def __init__(self, session: AsyncSession):
        self.session = session
        self.asset_repository = KnowledgeAssetRepository(session)
        self.document_repository = KnowledgeDocumentRepository(session)
        self.version_repository = KnowledgeDocumentVersionRepository(session)
        self.outbox_repository = OutboxEventRepository(session)

    @staticmethod
    def _normalize_required(value: str, field_name: str, max_length: int) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError(f"{field_name}不能为空")
        if len(normalized) > max_length:
            raise ValueError(f"{field_name}不能超过{max_length}个字符")
        return normalized

    @staticmethod
    def _normalize_optional(value: str | None) -> str | None:
        return value.strip() or None if value is not None else None

    @staticmethod
    def _ensure_active(record, resource_name: str) -> None:
        # archived/deleting 资源不允许继续创建或修改下游业务数据。
        if record.status != "active":
            raise ValueError(f"{resource_name}已归档或不可用，不能执行此操作")

    async def create_asset(
        self,
        user_id: str,
        title: str,
        asset_type: str,
        description: str | None = None,
    ) -> KnowledgeAsset:
        normalized_title = self._normalize_required(title, "资产标题", 200)
        if asset_type not in self.VALID_ASSET_TYPES:
            raise ValueError("资产类型只能是 book、course、project 或 topic")
        asset = KnowledgeAsset(
            user_id=user_id,
            title=normalized_title,
            asset_type=asset_type,
            description=self._normalize_optional(description),
        )
        return await self.asset_repository.create(asset)

    async def get_asset(self, asset_id: UUID, user_id: str) -> KnowledgeAsset | None:
        return await self.asset_repository.get_by_id_and_user_id(asset_id, user_id)

    async def list_assets(self, user_id: str) -> list[KnowledgeAsset]:
        return await self.asset_repository.list_by_user_id(user_id)

    async def update_asset(
        self,
        asset_id: UUID,
        user_id: str,
        title: str | None = None,
        asset_type: str | None = None,
        description: str | None = None,
    ) -> KnowledgeAsset:
        # 更新前锁定资产行，避免与并发归档或其他更新交错。
        asset = await self.asset_repository.lock_by_id_and_user_id(asset_id, user_id)
        if asset is None:
            raise ValueError("知识资产不存在或无权访问")
        self._ensure_active(asset, "知识资产")
        fields = {}
        if title is not None:
            fields["title"] = self._normalize_required(title, "资产标题", 200)
        if asset_type is not None:
            if asset_type not in self.VALID_ASSET_TYPES:
                raise ValueError("资产类型只能是 book、course、project 或 topic")
            fields["asset_type"] = asset_type
        if description is not None:
            fields["description"] = self._normalize_optional(description)
        if not fields:
            raise ValueError("请至少提供一个需要修改的字段")
        return await self.asset_repository.update(asset, **fields)

    async def archive_asset(self, asset_id: UUID, user_id: str) -> KnowledgeAsset:
        asset = await self.asset_repository.lock_by_id_and_user_id(asset_id, user_id)
        if asset is None:
            raise ValueError("知识资产不存在或无权访问")
        if asset.status == "deleting":
            raise ValueError("知识资产正在删除，不能归档")
        if asset.status != "archived":
            return await self.asset_repository.update(asset, status="archived")
        return asset

    async def create_document(
        self,
        asset_id: UUID,
        user_id: str,
        title: str,
    ) -> KnowledgeDocument:
        asset = await self.asset_repository.lock_by_id_and_user_id(asset_id, user_id)
        if asset is None:
            raise ValueError("知识资产不存在或无权访问")
        self._ensure_active(asset, "知识资产")
        document = KnowledgeDocument(
            asset_id=asset.id,
            title=self._normalize_required(title, "文档标题", 300),
        )
        return await self.document_repository.create(document)

    async def get_document(
        self, document_id: UUID, user_id: str
    ) -> KnowledgeDocument | None:
        return await self.document_repository.get_by_id_and_user_id(document_id, user_id)

    async def list_documents(
        self, asset_id: UUID, user_id: str
    ) -> list[KnowledgeDocument]:
        asset = await self.asset_repository.get_by_id_and_user_id(asset_id, user_id)
        if asset is None:
            raise ValueError("知识资产不存在或无权访问")
        return await self.document_repository.list_by_asset_id(asset_id)

    async def update_document(
        self,
        document_id: UUID,
        user_id: str,
        title: str | None = None,
    ) -> KnowledgeDocument:
        existing = await self.document_repository.get_by_id_and_user_id(document_id, user_id)
        if existing is None:
            raise ValueError("知识文档不存在或无权访问")
        # 所有跨实体写操作统一按 Asset → Document 的顺序加锁。
        asset = await self.asset_repository.lock_by_id_and_user_id(existing.asset_id, user_id)
        if asset is None:
            raise ValueError("知识资产不存在或无权访问")
        self._ensure_active(asset, "知识资产")
        document = await self.document_repository.lock_by_id_and_user_id(document_id, user_id)
        if document is None:
            raise ValueError("知识文档不存在或无权访问")
        self._ensure_active(document, "知识文档")
        normalized_title = (
            self._normalize_required(title, "文档标题", 300) if title is not None else None
        )
        if normalized_title is None:
            raise ValueError("请至少提供一个需要修改的字段")
        return await self.document_repository.update(document, title=normalized_title)

    async def archive_document(
        self, document_id: UUID, user_id: str
    ) -> KnowledgeDocument:
        existing = await self.document_repository.get_by_id_and_user_id(document_id, user_id)
        if existing is None:
            raise ValueError("知识文档不存在或无权访问")
        asset = await self.asset_repository.lock_by_id_and_user_id(existing.asset_id, user_id)
        if asset is None:
            raise ValueError("知识资产不存在或无权访问")
        document = await self.document_repository.lock_by_id_and_user_id(document_id, user_id)
        if document is None:
            raise ValueError("知识文档不存在或无权访问")
        if document.status == "deleting":
            raise ValueError("知识文档正在删除，不能归档")
        if document.status != "archived":
            return await self.document_repository.update(document, status="archived")
        return document

    async def get_document_version(
        self,
        document_id: UUID,
        version_id: UUID,
        user_id: str,
    ) -> KnowledgeDocumentVersion | None:
        document = await self.document_repository.get_by_id_and_user_id(document_id, user_id)
        if document is None:
            return None
        return await self.version_repository.get_by_id_and_document_id(version_id, document_id)

    async def list_document_versions(
        self, document_id: UUID, user_id: str
    ) -> list[KnowledgeDocumentVersion]:
        document = await self.document_repository.get_by_id_and_user_id(document_id, user_id)
        if document is None:
            raise ValueError("知识文档不存在或无权访问")
        return await self.version_repository.list_by_document_id(document_id)

    async def create_document_version_from_upload(
        self,
        document_id: UUID,
        user_id: str,
        original_filename: str,
        media_type: str,
        file_size_bytes: int,
        checksum_sha256: str,
        storage_provider: str,
        storage_key: str,
        pipeline_version: str,
        content_origin: str = "original",
    ) -> KnowledgeDocumentVersion:
        """
        仅供 KnowledgeUploadCoordinator 的 T2 业务事务调用。
        调用方必须已完成 OSS 上传；本方法不执行对象存储操作或事务提交。
        """
        existing = await self.document_repository.get_by_id_and_user_id(document_id, user_id)
        if existing is None:
            raise ValueError("知识文档不存在或无权访问")
        # T2 再次检查父资产和文档状态；锁顺序固定为 Asset → Document。
        asset = await self.asset_repository.lock_by_id_and_user_id(existing.asset_id, user_id)
        if asset is None:
            raise ValueError("知识资产不存在或无权访问")
        self._ensure_active(asset, "知识资产")
        document = await self.document_repository.lock_by_id_and_user_id(document_id, user_id)
        if document is None:
            raise ValueError("知识文档不存在或无权访问")
        self._ensure_active(document, "知识文档")

        filename = self._normalize_required(original_filename, "原始文件名", 512)
        normalized_media_type = self._normalize_required(media_type, "媒体类型", 128)
        normalized_provider = self._normalize_required(storage_provider, "存储提供方", 32)
        normalized_storage_key = storage_key.strip()
        if not normalized_storage_key:
            raise ValueError("存储对象键不能为空")
        normalized_pipeline_version = self._normalize_required(pipeline_version, "Pipeline 版本", 64)
        if file_size_bytes < 0:
            raise ValueError("文件大小不能小于零")
        if len(checksum_sha256) != 64 or any(
            char not in "0123456789abcdefABCDEF" for char in checksum_sha256
        ):
            raise ValueError("SHA-256 校验值必须是 64 位十六进制字符串")
        if content_origin not in self.VALID_CONTENT_ORIGINS:
            raise ValueError("不支持的内容来源类型")

        # 当前版本指针只表示已完成版本；新版本号基于所有已创建版本分配。Document 已加锁，因此同文档创建会串行执行。
        latest_version = await self.version_repository.get_latest_version_number(document.id)
        version_number = latest_version + 1
        version_id = uuid4()
        version = KnowledgeDocumentVersion(
            id=version_id,
            document_id=document.id,
            version=version_number,
            original_filename=filename,
            media_type=normalized_media_type,
            file_size_bytes=file_size_bytes,
            checksum_sha256=checksum_sha256.lower(),
            storage_provider=normalized_provider,
            storage_key=normalized_storage_key,
            content_origin=content_origin,
            processing_status="pending",
            pipeline_version=normalized_pipeline_version,
        )
        # 版本记录与 Outbox 事件必须处于同一事务，避免出现版本已创建但没有处理任务的孤儿记录。
        await self.version_repository.create(version)

        event = OutboxEvent(
            idempotency_key=f"knowledge.document.process:{version_id}",
            event_type="knowledge.document.process",
            aggregate_type="knowledge_document",
            aggregate_id=document.id,
            aggregate_version=version_number,
            event_payload={
                "document_version_id": str(version_id),
                "pipeline_version": normalized_pipeline_version,
            },
        )
        # Repository 只 flush；T2 调用方统一提交版本、事件和上传意图状态。
        await self.outbox_repository.create(event)
        return version
