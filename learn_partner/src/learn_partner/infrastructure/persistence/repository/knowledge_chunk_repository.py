from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from learn_partner.infrastructure.persistence.database.model import KnowledgeChunk


class KnowledgeChunkRepository:
    """知识 Chunk 数据访问层。"""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def create_many(self, chunks: list[KnowledgeChunk]) -> list[KnowledgeChunk]:
        if not chunks:
            return []
        self.session.add_all(chunks)
        await self.session.flush()
        return chunks

    async def list_by_document_version_id(self, document_version_id: UUID) -> list[KnowledgeChunk]:
        statement = (
            select(KnowledgeChunk)
            .where(KnowledgeChunk.document_version_id == document_version_id)
            .order_by(KnowledgeChunk.chunk_index)
        )
        result = await self.session.execute(statement)
        return list(result.scalars().all())

    async def delete_by_document_version_id(self, document_version_id: UUID) -> int:
        statement = delete(KnowledgeChunk).where(KnowledgeChunk.document_version_id == document_version_id)
        result = await self.session.execute(statement)
        return result.rowcount or 0
