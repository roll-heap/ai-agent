import re
from enum import Enum, StrEnum
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from learning_companion.infrastructure.persistence.database.model import KnowledgeAsset, KnowledgeDocument, \
    KnowledgeDocumentVersion
from learning_companion.infrastructure.persistence.repository import KnowledgeAssetRepository, \
    KnowledgeDocumentRepository, KnowledgeDocumentVersionRepository


class AssetTypeEnum(Enum):
    BOOK = "book"
    COURSE = "course"
    PROJECT = "project"
    TOPIC = "topic"

    @staticmethod
    def list() -> list[str]:
        return [item.value for item in AssetTypeEnum]

class StatusEnum(Enum):
    ACTIVE = "active"
    ARCHIVED = "archived"
    DELETING = "deleting"

    @staticmethod
    def list() -> list[str]:
        return [item.value for item in StatusEnum]

class ContentOriginsEnum(Enum):
    ORIGINAL = "original"
    USER_NOTE = "user_note"
    AI_GENERATED = "ai_generated"
    USER_CONFIRMED = "user_confirmed"

    @staticmethod
    def list() -> list[str]:
        return [item.value for item in ContentOriginsEnum]

class DocumentStatusEnums(StrEnum):
    """知识文档版本处理状态。"""
    PENDING = "pending"
    # 正在解析原始文件。
    PARSING = "parsing"
    # 正在进行语义切分。
    CHUNKING = "chunking"
    # 正在构建向量索引。
    # 本专题暂时只进入该状态，不真正执行向量索引。
    INDEXING = "indexing"
    # 所有处理阶段完成。当前专题不允许进入该状态。
    READY = "ready"
    # 处理失败。
    FAILED = "failed"

_UNSET = object()

class KnowledgeService:
    """
    知识库领域服务

    当前文档状态
        版本 V1   -> 当前生效
    上传新文件后
        版本 V1   ->  继续生效
        版本 V2   ->  pending
    版本V2 完成解析、切分、向量索引
        版本 V1   ->  历史版本
        版本 V2   ->  当前生效
    这样可以保证新版本处理失败时，旧版本仍然可以正常检索。
    """
    SHA256_PATTERN = re.compile(r"^[0-9a-fA-F]{64}$")

    def __init__(self, session:AsyncSession):
        self.session = session
        self.asset_repository = KnowledgeAssetRepository(session=session)
        self.document_repository = KnowledgeDocumentRepository(session=session)
        self.version_repository = KnowledgeDocumentVersionRepository(session=session)

    # ============================================================
    # 基础校验
    # ============================================================
    @staticmethod
    def _normalize_required_text(value:str, field_name:str, max_length:int) -> str:
        if not isinstance(value, str):
            raise ValueError(f"{field_name}必须是字符串")
        value = value.strip()
        if not value:
            raise ValueError(f"{field_name}不能为空")
        if len(value) > max_length:
            raise ValueError(f"{field_name}不能超过{max_length}个字符")
        return value

    @staticmethod
    def _normalize_optional_text(value:str|None) -> str|None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("可选文本字段必须是字符串或None")
        value = value.strip()
        return value or None

    @staticmethod
    def _validate_asset_type(asset_type:str) -> None:
        if asset_type not in AssetTypeEnum.list():
            raise ValueError("不支持的知识资产类型")

    @staticmethod
    def _validate_content_origin(content_origin:str) -> None:
        if content_origin not in ContentOriginsEnum.list():
            raise ValueError("不支持的文档内容来源类型")

    @staticmethod
    def _validate_parsed_structure(parsed_structure:dict) -> None:
        if not isinstance(parsed_structure, dict):
            raise ValueError("parsed_structure 必须是 JSON 对象")

    @staticmethod
    def _validate_file_metadata(
        *,
        file_size_bytes: int | None,
        checksum_sha256: str | None,
        storage_provider: str | None,
        storage_key: str | None,
    ) -> tuple[str | None, str | None, str | None]:
        if file_size_bytes is not None:
            if isinstance(file_size_bytes, bool) or not isinstance(file_size_bytes, int):
                raise ValueError("文件大小必须是整数")
            if file_size_bytes < 0:
                raise ValueError("文件大小不能小于零")

        if checksum_sha256 is not None:
            if not isinstance(checksum_sha256, str):
                raise ValueError("checksum_sha256 必须是字符串")
            checksum_sha256 = checksum_sha256.strip()
            if not KnowledgeService.SHA256_PATTERN.fullmatch(checksum_sha256):
                raise ValueError("checksum_sha256 必须是有效的 SHA-256 值")
            checksum_sha256 = checksum_sha256.lower()

        if (storage_provider is None) != (storage_key is None):
            raise ValueError("storage_provider 和 storage_key 必须同时设置或同时为空")

        if storage_provider is not None:
            if not isinstance(storage_provider, str) or not isinstance(storage_key, str):
                raise ValueError("storage_provider 和 storage_key 必须是字符串")
            storage_provider = storage_provider.strip()
            storage_key = storage_key.strip()
            if not storage_provider or not storage_key:
                raise ValueError("文件存储提供方和定位键不能为空")
            if len(storage_provider) > 32:
                raise ValueError("storage_provider 不能超过32个字符")

        return checksum_sha256, storage_provider, storage_key

    async def _get_active_asset_for_update(self, asset_id: UUID, user_id: str) -> KnowledgeAsset:
        """锁定资产并校验用户归属及可操作状态。"""
        asset = await self.asset_repository.lock_by_id_and_user_id(asset_id, user_id)
        if asset is None:
            raise ValueError("知识资产不存在或不属于当前用户")
        if asset.status != StatusEnum.ACTIVE.value:
            raise ValueError("只有 active 状态的知识资产允许此操作")
        return asset

    async def _get_active_document_for_query(
        self,
        document_id: UUID,
        user_id: str,
    ) -> KnowledgeDocument | None:
        """查询文档并校验文档及所属资产均处于 active 状态。"""
        document = await self.document_repository.get_by_id_and_user_id(document_id, user_id)
        if document is None:
            return None
        if document.status != StatusEnum.ACTIVE.value:
            raise ValueError("该知识文档不可用")

        asset = await self.asset_repository.get_by_id_and_user_id(document.asset_id, user_id)
        if asset is None:
            raise ValueError("知识资产不存在或不属于当前用户")
        if asset.status != StatusEnum.ACTIVE.value:
            raise ValueError("所属知识资产不可用")

        return document

    async def _get_active_document_for_update(self, document_id: UUID, user_id: str) -> tuple[KnowledgeAsset, KnowledgeDocument]:
        """
        按 Asset -> Document 顺序加锁。
        先锁父资产，保证资产归档与文档写操作之间的并发边界。
        """
        document = await self.document_repository.get_by_id_and_user_id(document_id, user_id)
        if document is None:
            raise ValueError("知识文档不存在或不属于当前用户")
        asset = await self._get_active_asset_for_update(document.asset_id, user_id)
        document = await self.document_repository.lock_by_id_and_user_id(document_id, user_id)
        if document is None:
            raise ValueError("知识文档不存在或不属于当前用户")
        if document.asset_id != asset.id:
            raise RuntimeError("知识文档所属资产发生变化")
        if document.status != StatusEnum.ACTIVE.value:
            raise ValueError("只有 active 状态的知识文档允许此操作")
        return asset, document

    # ============================================================
    # 知识资产
    # ============================================================
    async def create_asset(self, user_id:str, title:str, asset_type:str, description:str|None = None) -> KnowledgeAsset:
        """创建知识资产。"""
        if not user_id or not user_id.strip():
            raise ValueError("user_id 不能为空")
        title = self._normalize_required_text(title, "知识资产标题", 200,)
        self._validate_asset_type(asset_type)
        description = self._normalize_optional_text(description)
        asset = KnowledgeAsset(id=uuid4(), user_id=user_id, title=title, asset_type=asset_type, description=description, status=StatusEnum.ACTIVE.value)
        return await self.asset_repository.create(asset)

    async def get_asset(self, asset_id: UUID, user_id: str) -> KnowledgeAsset | None:
        """查询知识资产详情。"""
        return await self.asset_repository.get_by_id_and_user_id(asset_id, user_id)

    async def list_assets(self, user_id:str, status:str|None = StatusEnum.ACTIVE.value) -> list[KnowledgeAsset]:
        """查询用户知识资产列表。"""
        if status is not None and status not in StatusEnum.list():
            raise ValueError("不支持的知识资产状态")
        return await self.asset_repository.list_by_user_id(user_id, status)

    async def update_asset(self, asset_id:UUID, user_id:str, title:str|None = None, asset_type:str|None = None, description:str|None|object = _UNSET) -> KnowledgeAsset:
        """更新知识资产基本信息。"""
        asset = await self._get_active_asset_for_update(asset_id, user_id,)

        if title is not None:
            title = self._normalize_required_text(title, "知识资产标题", 200,)
        else:
            title = asset.title

        if asset_type is not None:
            self._validate_asset_type(asset_type)
        else:
            asset_type = asset.asset_type

        if description is not _UNSET:
            description = self._normalize_optional_text(description)
        else:
            description = asset.description

        return await self.asset_repository.update(asset, title=title, description=description, asset_type=asset_type)

    async def archive_asset(self, asset_id: UUID, user_id: str) -> KnowledgeAsset:
        """归档知识资产，保留全部历史数据。"""
        asset = await self.asset_repository.lock_by_id_and_user_id(asset_id, user_id,)
        if asset is None:
            raise ValueError("知识资产不存在或不属于当前用户")

        if asset.status == StatusEnum.DELETING.value:
            raise ValueError("正在删除的知识资产不能归档")

        if asset.status == StatusEnum.ARCHIVED.value:
            return asset

        return await self.asset_repository.update_status(asset, StatusEnum.ARCHIVED.value)

    async def restore_asset(self, asset_id:UUID, user_id:str) -> KnowledgeAsset:
        """恢复已归档的知识资产。"""
        asset = await self.asset_repository.lock_by_id_and_user_id(asset_id, user_id)
        if asset is None:
            raise ValueError("知识资产不存在或不属于当前用户")
        if asset.status == StatusEnum.DELETING.value:
            raise ValueError("正在删除的知识资产不能恢复")
        if asset.status == StatusEnum.ACTIVE.value:
            return asset
        return await self.asset_repository.update_status(asset, StatusEnum.ACTIVE.value)

    # ============================================================
    # 知识文档
    # ============================================================
    async def create_document(self, asset_id: UUID, user_id: str, title: str,) -> KnowledgeDocument:
        """在指定知识资产下创建文档。"""
        asset = await self._get_active_asset_for_update(asset_id, user_id)
        title = self._normalize_required_text(title, "知识文档标题", 300)
        document = KnowledgeDocument(
            id=uuid4(),
            asset_id=asset.id,
            title=title,
            current_version=None,
            current_version_id=None,
            status=StatusEnum.ACTIVE.value,
        )
        return await self.document_repository.create(document)

    async def get_document(self, document_id:UUID, user_id:str) -> KnowledgeDocument|None:
        """查询知识文档详情。"""
        return await self._get_active_document_for_query(document_id, user_id)

    async def list_documents(self, asset_id:UUID, user_id:str, status:str|None = StatusEnum.ACTIVE.value) -> list[KnowledgeDocument]:
        """查询知识资产下的文档列表。"""
        asset = await self.asset_repository.get_by_id_and_user_id(asset_id, user_id)
        if asset is None:
            raise ValueError("知识资产不存在或不属于当前用户")
        if asset.status != StatusEnum.ACTIVE.value:
            raise ValueError("当前知识资产不可用")
        if status is not None and status not in StatusEnum.list():
            raise ValueError("不支持的知识文档状态")
        return await self.document_repository.list_by_asset(asset_id, user_id, status)

    async def update_document_title(self, document_id:UUID, user_id:str, title:str) -> KnowledgeDocument:
        """更新知识文档标题。"""
        _, document = await self._get_active_document_for_update(document_id, user_id)
        title = self._normalize_required_text(title, "知识文档标题", 300)
        return await self.document_repository.update_title(document, title)

    async def archive_document(self, document_id: UUID, user_id: str) -> KnowledgeDocument:
        """归档知识文档，保留历史版本和 Chunk。"""
        document = await self.document_repository.get_by_id_and_user_id(document_id, user_id)
        if document is None:
            raise ValueError("知识文档不存在或不属于当前用户")
        asset = await self.asset_repository.lock_by_id_and_user_id(document.asset_id, user_id)
        if asset is None:
            raise ValueError("知识资产不存在或不属于当前用户")
        if asset.status == StatusEnum.DELETING.value:
            raise ValueError("正在删除的知识资产不能归档")
        document = await self.document_repository.lock_by_id_and_user_id(document_id, user_id)
        if document is None:
            raise ValueError("知识文档不存在或不属于当前用户")
        if document.status == StatusEnum.DELETING.value:
            raise ValueError("正在删除的知识文档不能归档")
        if document.status == StatusEnum.ARCHIVED.value:
            return document
        return await self.document_repository.update_status(document, StatusEnum.ARCHIVED.value)

    async def restore_document(self, document_id: UUID, user_id: str) -> KnowledgeDocument:
        """恢复已归档的知识文档。"""
        document = await self.document_repository.get_by_id_and_user_id(document_id, user_id)
        if document is None:
            raise ValueError("知识文档不存在或不属于当前用户")
        asset = await self.asset_repository.lock_by_id_and_user_id(document.asset_id, user_id)
        if asset is None:
            raise ValueError("知识资产不存在或不属于当前用户")
        if asset.status != StatusEnum.ACTIVE.value:
            raise ValueError("必须先恢复所属知识资产，才能恢复文档")
        document = await self.document_repository.lock_by_id_and_user_id(document_id, user_id)
        if document is None:
            raise ValueError("知识文档不存在或不属于当前用户")
        if document.status == StatusEnum.DELETING.value:
            raise ValueError("正在删除的知识文档不能恢复")
        if document.status == StatusEnum.ACTIVE.value:
            return document
        return await self.document_repository.update_status(document, StatusEnum.ACTIVE.value)

    # ============================================================
    # 文档版本
    # ============================================================
    async def create_document_version(
            self,
            document_id:UUID,
            user_id:str,
            *,
            content_origin:str,
            pipeline_version:str,
            parsed_structure:dict|None = None,
            original_filename:str|None = None,
            media_type:str|None = None,
            file_size_bytes:int|None = None,
            checksum_sha256:str|None = None,
            storage_provider:str|None = None,
            storage_key:str|None = None,
            source_uri:str|None = None
    ) -> KnowledgeDocumentVersion:
        """
        创建文档新版本。
        新版本初始状态固定为 pending。
        不在此处切换文档当前版本指针。
        """
        _, document = await self._get_active_document_for_update(document_id, user_id)
        self._validate_content_origin(content_origin)
        pipeline_version = self._normalize_required_text(pipeline_version, "pipeline_version", 64)
        if parsed_structure is None:
            parsed_structure = {}
        self._validate_parsed_structure(parsed_structure)
        checksum_sha256, storage_provider, storage_key = self._validate_file_metadata(
            file_size_bytes=file_size_bytes,
            checksum_sha256=checksum_sha256,
            storage_provider=storage_provider,
            storage_key=storage_key,
        )

        original_filename = self._normalize_optional_text(original_filename)
        if original_filename is not None and len(original_filename) > 512:
            raise ValueError("original_filename 不能超过512个字符")

        media_type = self._normalize_optional_text(media_type)
        if media_type is not None and len(media_type) > 128:
            raise ValueError("media_type 不能超过128个字符")

        source_uri = self._normalize_optional_text(source_uri)

        versions = await self.version_repository.list_versions(document.id, user_id)
        next_version = versions[0].version + 1 if versions else 1

        document_version = KnowledgeDocumentVersion(
            id=uuid4(),
            document_id=document.id,
            version=next_version,
            original_filename=original_filename,
            media_type=media_type,
            file_size_bytes=file_size_bytes,
            checksum_sha256=checksum_sha256,
            storage_provider=storage_provider,
            storage_key=storage_key,
            source_uri=source_uri,
            content_origin=content_origin,
            processing_status=DocumentStatusEnums.PENDING.value,
            parsed_structure=parsed_structure,
            pipeline_version=pipeline_version,
        )

        return await self.version_repository.create(document_version)

    async def get_document_version(self, version_id: UUID, document_id: UUID, user_id: str) -> KnowledgeDocumentVersion|None:
        """查询指定文档版本。"""
        document = await self._get_active_document_for_query(document_id, user_id)
        if document is None:
            return None
        return await self.version_repository.get_by_id_and_user_id(version_id, document_id, user_id)

    async def get_current_document_version(self, document_id: UUID, user_id: str) -> KnowledgeDocumentVersion | None:
        """查询文档当前生效版本。"""
        document = await self._get_active_document_for_query(document_id, user_id)
        if document is None:
            raise ValueError("知识文档不存在或不属于当前用户")
        return await self.version_repository.get_current_version(document)

    async def list_document_versions(self, document_id: UUID, user_id: str) -> list[KnowledgeDocumentVersion]:
        """查询文档全部历史版本。"""
        document = await self._get_active_document_for_query(document_id, user_id)
        if document is None:
            raise ValueError("知识文档不存在或不属于当前用户")
        return await self.version_repository.list_versions(document_id, user_id)

    async def activate_document_version(self, document_id: UUID, version_id: UUID, user_id: str) -> KnowledgeDocument:
        """
        将已完成处理和索引的版本切换为当前版本。

        processing_status == ready 表示解析、切分和向量索引均已完成。
        """
        _, document = await self._get_active_document_for_update(document_id, user_id)
        version = await self.version_repository.get_by_id_and_user_id(version_id, document_id, user_id)
        if version is None:
            raise ValueError("文档版本不存在或不属于当前用户")
        if version.processing_status != DocumentStatusEnums.READY.value:
            raise ValueError("只有 ready 状态的文档版本才能成为当前版本")

        if document.current_version is not None and version.version <= document.current_version:
            raise ValueError("只能激活比当前版本更新的文档版本")

        updated_document = await self.document_repository.advance_current_version(
            document,
            expected_version=document.current_version,
            expected_version_id=document.current_version_id,
            new_version=version.version,
            new_version_id=version.id
        )

        if updated_document is None:
            raise RuntimeError("切换文档当前版本发生并发冲突")

        return updated_document




