from uuid import UUID

from sqlalchemy import select, update, func
from sqlalchemy.ext.asyncio import AsyncSession

from learning_companion.infrastructure.persistence.database.model import KnowledgeAsset, KnowledgeDocument


class KnowledgeDocumentRepository:
    """知识文档数据访问层。"""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(self, document: KnowledgeDocument) -> KnowledgeDocument:
        """创建知识文档。"""
        self.session.add(document)
        await self.session.flush()
        return document

    async def get_by_id_and_user_id(self, document_id: UUID, user_id: str) -> KnowledgeDocument | None:
        """根据文档 ID 和用户 ID 查询文档，校验所属资产。"""
        statement = (
            select(KnowledgeDocument).join(KnowledgeAsset, KnowledgeAsset.id == KnowledgeDocument.asset_id)
            .where(KnowledgeDocument.id == document_id, KnowledgeAsset.user_id == user_id)
        )
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def list_by_asset(self, asset_id: UUID, user_id: str, status: str | None = None) -> list[KnowledgeDocument]:
        """查询指定资产下的文档，校验资产所属用户。"""
        statement = (
            select(KnowledgeDocument).join(KnowledgeAsset, KnowledgeAsset.id == KnowledgeDocument.asset_id)
            .where(KnowledgeDocument.asset_id == asset_id, KnowledgeAsset.user_id == user_id))
        if status is not None:
            statement = statement.where(KnowledgeDocument.status == status,)
        statement = statement.order_by(KnowledgeDocument.updated_at.desc(), KnowledgeDocument.created_at.desc())

        result = await self.session.execute(statement)
        return list(result.scalars().all())

    async def lock_by_id_and_user_id(self, document_id: UUID, user_id: str,) -> KnowledgeDocument | None:
        """根据文档 ID 和用户 ID 锁定文档记录。"""
        statement = (select(KnowledgeDocument).join(KnowledgeAsset, KnowledgeAsset.id == KnowledgeDocument.asset_id,)
            .where(KnowledgeDocument.id == document_id, KnowledgeAsset.user_id == user_id,)
            .with_for_update(of=KnowledgeDocument)
            .execution_options(populate_existing=True))
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def update_title(self, document: KnowledgeDocument, title: str,) -> KnowledgeDocument:
        """更新文档标题。"""
        document.title = title
        await self.session.flush()
        return document

    async def update_status(self, document: KnowledgeDocument, status: str,) -> KnowledgeDocument:
        """更新文档生命周期状态。"""
        document.status = status
        await self.session.flush()
        return document

    async def advance_current_version(self, document: KnowledgeDocument, expected_version: int | None, expected_version_id: UUID | None, new_version: int, new_version_id: UUID,) -> KnowledgeDocument | None:
        """
        使用乐观锁推进文档当前版本指针。

        expected_version 和 expected_version_id 必须同时符合数据库当前值。
        首次创建版本时，两个 expected 参数均为 None。

        返回 None 表示版本指针已被其他事务修改。
        """
        statement = (
            update(KnowledgeDocument).where(
                KnowledgeDocument.id == document.id,
                KnowledgeDocument.asset_id == document.asset_id,
                KnowledgeDocument.current_version.is_not_distinct_from(expected_version),
                KnowledgeDocument.current_version_id.is_not_distinct_from(expected_version_id),
            ).values(
                current_version=new_version,
                current_version_id=new_version_id,
                updated_at=func.now(),
            ).returning(KnowledgeDocument)
        )
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()