from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from learn_partner.infrastructure.persistence.database.model import KnowledgeAsset, KnowledgeDocument
from learn_partner.infrastructure.persistence.repository import (
    KnowledgeAssetRepository,
    KnowledgeDocumentRepository,
    KnowledgeDocumentVersionRepository,
)


class KnowledgeService:
    """知识资产和文档元数据领域服务。

    Service 负责业务校验与领域规则；事务由 HTTP 请求依赖或独立应用入口管理。
    文件上传、版本事件生产和文档解析由后续入库阶段的专用组件负责。
    """

    ASSET_TYPES = {"book", "course", "project", "topic"}
    ASSET_STATUSES = {"active", "archived", "deleting"}
    DOCUMENT_STATUSES = {"active", "archived", "deleting"}

    def __init__(self, session: AsyncSession):
        self.session = session
        self.asset_repository = KnowledgeAssetRepository(session)
        self.document_repository = KnowledgeDocumentRepository(session)
        self.version_repository = KnowledgeDocumentVersionRepository(session)

    @staticmethod
    def _normalize_required_text(value: str, field_name: str, max_length: int) -> str:
        if not isinstance(value, str):
            raise ValueError(f"{field_name}必须是字符串")
        normalized = value.strip()
        if not normalized:
            raise ValueError(f"{field_name}不能为空")
        if len(normalized) > max_length:
            raise ValueError(f"{field_name}不能超过{max_length}个字符")
        return normalized

    async def create_asset(
        self,
        user_id: str,
        title: str,
        asset_type: str,
        description: str | None = None,
    ) -> KnowledgeAsset:
        if not user_id or not user_id.strip():
            raise ValueError("用户标识不能为空")
        normalized_title = self._normalize_required_text(title, "知识资产标题", 200)
        if asset_type not in self.ASSET_TYPES:
            raise ValueError("知识资产类型只能是 book、course、project 或 topic")
        normalized_description = description.strip() if description and description.strip() else None
        return await self.asset_repository.create(
            KnowledgeAsset(
                user_id=user_id,
                title=normalized_title,
                asset_type=asset_type,
                description=normalized_description,
            )
        )

    async def get_asset(self, asset_id: UUID, user_id: str) -> KnowledgeAsset | None:
        return await self.asset_repository.get_by_id_and_user_id(asset_id, user_id)

    async def list_assets(
        self,
        user_id: str,
        status: str | None = "active",
    ) -> list[KnowledgeAsset]:
        if status is not None and status not in self.ASSET_STATUSES:
            raise ValueError("知识资产状态不合法")
        return await self.asset_repository.list_by_user_id(user_id, status)

    async def update_asset(
        self,
        asset_id: UUID,
        user_id: str,
        *,
        title: str | None = None,
        description: str | None = None,
    ) -> KnowledgeAsset:
        asset = await self.asset_repository.lock_by_id_and_user_id(asset_id, user_id)
        if asset is None:
            raise ValueError("知识资产不存在或无权访问")
        if asset.status == "deleting":
            raise ValueError("知识资产正在删除，不能修改")
        fields = {}
        if title is not None:
            fields["title"] = self._normalize_required_text(title, "知识资产标题", 200)
        if description is not None:
            fields["description"] = description.strip() or None
        if not fields:
            raise ValueError("请至少提供一个需要修改的字段")
        return await self.asset_repository.update(asset, **fields)

    async def change_asset_status(
        self,
        asset_id: UUID,
        user_id: str,
        status: str,
    ) -> KnowledgeAsset:
        if status not in {"active", "archived"}:
            raise ValueError("用户操作只允许将知识资产设为 active 或 archived")
        asset = await self.asset_repository.lock_by_id_and_user_id(asset_id, user_id)
        if asset is None:
            raise ValueError("知识资产不存在或无权访问")
        if asset.status == "deleting":
            raise ValueError("知识资产正在删除，不能修改状态")
        return await self.asset_repository.update(asset, status=status)

    async def create_document(
        self,
        user_id: str,
        asset_id: UUID,
        title: str,
    ) -> KnowledgeDocument:
        asset = await self.asset_repository.lock_by_id_and_user_id(asset_id, user_id)
        if asset is None:
            raise ValueError("知识资产不存在或无权访问")
        if asset.status != "active":
            raise ValueError("只有 active 状态的知识资产可以新增文档")
        normalized_title = self._normalize_required_text(title, "文档标题", 300)
        return await self.document_repository.create(
            KnowledgeDocument(asset_id=asset.id, title=normalized_title)
        )

    async def get_document(self, document_id: UUID, user_id: str) -> KnowledgeDocument | None:
        return await self.document_repository.get_by_id_and_user_id(document_id, user_id)

    async def list_documents(
        self,
        asset_id: UUID,
        user_id: str,
        status: str | None = "active",
    ) -> list[KnowledgeDocument]:
        asset = await self.asset_repository.get_by_id_and_user_id(asset_id, user_id)
        if asset is None:
            raise ValueError("知识资产不存在或无权访问")
        if status is not None and status not in self.DOCUMENT_STATUSES:
            raise ValueError("知识文档状态不合法")
        return await self.document_repository.list_by_asset_id(asset_id, status)

    async def update_document_title(
        self,
        document_id: UUID,
        user_id: str,
        title: str,
    ) -> KnowledgeDocument:
        document = await self.document_repository.lock_by_id_and_user_id(document_id, user_id)
        if document is None:
            raise ValueError("知识文档不存在或无权访问")
        if document.status == "deleting":
            raise ValueError("知识文档正在删除，不能修改")
        normalized_title = self._normalize_required_text(title, "文档标题", 300)
        return await self.document_repository.update(document, title=normalized_title)

    async def change_document_status(
        self,
        document_id: UUID,
        user_id: str,
        status: str,
    ) -> KnowledgeDocument:
        if status not in {"active", "archived"}:
            raise ValueError("用户操作只允许将知识文档设为 active 或 archived")
        document = await self.document_repository.lock_by_id_and_user_id(document_id, user_id)
        if document is None:
            raise ValueError("知识文档不存在或无权访问")
        if document.status == "deleting":
            raise ValueError("知识文档正在删除，不能修改状态")
        return await self.document_repository.update(document, status=status)

    async def list_document_versions(
        self,
        document_id: UUID,
        user_id: str,
    ):
        document = await self.document_repository.get_by_id_and_user_id(document_id, user_id)
        if document is None:
            raise ValueError("知识文档不存在或无权访问")
        return await self.version_repository.list_by_document_id(document.id)
