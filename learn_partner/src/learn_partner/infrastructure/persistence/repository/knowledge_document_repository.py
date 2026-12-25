from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from learn_partner.infrastructure.persistence.database.model import KnowledgeAsset, KnowledgeDocument


class KnowledgeDocumentRepository:
    """知识文档数据访问层；关联归属由查询显式校验。"""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(self, document: KnowledgeDocument) -> KnowledgeDocument:
        self.session.add(document)
        await self.session.flush()
        return document

    async def get_by_id(self, document_id: UUID) -> KnowledgeDocument | None:
        result = await self.session.execute(
            select(KnowledgeDocument).where(KnowledgeDocument.id == document_id)
        )
        return result.scalar_one_or_none()

    async def get_by_id_and_user_id(self, document_id: UUID, user_id: str) -> KnowledgeDocument | None:
        statement = (
            select(KnowledgeDocument)
            .join(KnowledgeAsset, KnowledgeAsset.id == KnowledgeDocument.asset_id)
            .where(KnowledgeDocument.id == document_id, KnowledgeAsset.user_id == user_id)
        )
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def lock_by_id_and_user_id(self, document_id: UUID, user_id: str) -> KnowledgeDocument | None:
        statement = (
            select(KnowledgeDocument)
            .join(KnowledgeAsset, KnowledgeAsset.id == KnowledgeDocument.asset_id)
            .where(KnowledgeDocument.id == document_id, KnowledgeAsset.user_id == user_id)
            .with_for_update(of=KnowledgeDocument)
            .execution_options(populate_existing=True)
        )
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def list_by_asset_id(self, asset_id: UUID, status: str | None = None) -> list[KnowledgeDocument]:
        statement = select(KnowledgeDocument).where(KnowledgeDocument.asset_id == asset_id)
        if status is not None:
            statement = statement.where(KnowledgeDocument.status == status)
        statement = statement.order_by(KnowledgeDocument.updated_at.desc(), KnowledgeDocument.id)
        result = await self.session.execute(statement)
        return list(result.scalars().all())

    async def update(self, document: KnowledgeDocument, **fields) -> KnowledgeDocument:
        for field, value in fields.items():
            setattr(document, field, value)
        await self.session.flush()
        return document
