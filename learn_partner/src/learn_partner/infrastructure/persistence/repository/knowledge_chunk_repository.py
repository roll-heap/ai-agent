from collections.abc import Mapping, Sequence
from typing import Any
from uuid import UUID

from sqlalchemy import delete, insert, select
from sqlalchemy.ext.asyncio import AsyncSession

from learn_partner.infrastructure.persistence.database.model import KnowledgeChunk


class KnowledgeChunkRepository:
    """知识 Chunk 数据访问层；批量写入使用 Core executemany。"""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def create_many(
        self, chunks: Sequence[Mapping[str, Any]]
    ) -> int:
        if not chunks:
            return 0

        rows = [dict(chunk) for chunk in chunks]
        await self.session.execute(insert(KnowledgeChunk), rows)
        return len(rows)

    async def list_by_document_version_id(
        self, document_version_id: UUID
    ) -> list[KnowledgeChunk]:
        statement = (
            select(KnowledgeChunk)
            .where(KnowledgeChunk.document_version_id == document_version_id)
            .order_by(KnowledgeChunk.chunk_index)
        )
        result = await self.session.execute(statement)
        return list(result.scalars().all())

    async def delete_by_document_version_id(self, document_version_id: UUID) -> int:
        statement = delete(KnowledgeChunk).where(
            KnowledgeChunk.document_version_id == document_version_id
        )
        result = await self.session.execute(statement)
        return result.rowcount or 0
