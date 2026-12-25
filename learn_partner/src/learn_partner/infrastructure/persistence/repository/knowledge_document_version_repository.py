from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from learn_partner.infrastructure.persistence.database.model import KnowledgeDocumentVersion


class KnowledgeDocumentVersionRepository:
    """文档版本数据访问层。"""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(self, version: KnowledgeDocumentVersion) -> KnowledgeDocumentVersion:
        self.session.add(version)
        await self.session.flush()
        return version

    async def get_by_id(self, version_id: UUID) -> KnowledgeDocumentVersion | None:
        result = await self.session.execute(
            select(KnowledgeDocumentVersion).where(KnowledgeDocumentVersion.id == version_id)
        )
        return result.scalar_one_or_none()

    async def get_by_id_and_document_id(
        self,
        version_id: UUID,
        document_id: UUID,
    ) -> KnowledgeDocumentVersion | None:
        statement = select(KnowledgeDocumentVersion).where(
            KnowledgeDocumentVersion.id == version_id,
            KnowledgeDocumentVersion.document_id == document_id,
        )
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def list_by_document_id(self, document_id: UUID) -> list[KnowledgeDocumentVersion]:
        statement = (
            select(KnowledgeDocumentVersion)
            .where(KnowledgeDocumentVersion.document_id == document_id)
            .order_by(KnowledgeDocumentVersion.version.desc())
        )
        result = await self.session.execute(statement)
        return list(result.scalars().all())

    async def get_max_version_number(self, document_id: UUID) -> int:
        statement = select(func.coalesce(func.max(KnowledgeDocumentVersion.version), 0)).where(
            KnowledgeDocumentVersion.document_id == document_id
        )
        result = await self.session.execute(statement)
        return int(result.scalar_one())
