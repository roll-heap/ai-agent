from collections.abc import Mapping, Sequence
from typing import Any
from uuid import UUID

from sqlalchemy import delete, insert, select
from sqlalchemy.ext.asyncio import AsyncSession

from learn_partner.infrastructure.persistence.database.model import KnowledgeChunk


class KnowledgeChunkRepository:
    """知识 Chunk 数据访问层；批量写入使用 Core executemany。"""

    # 与其他 Repository 共用调用方 Session，不在此处提交事务。
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create_many(
        self, chunks: Sequence[Mapping[str, Any]]
    ) -> int:
        if not chunks:
            return 0

        # Core executemany 批量写入，避免逐条 ORM add/flush 的额外开销。
        rows = [dict(chunk) for chunk in chunks]
        await self.session.execute(insert(KnowledgeChunk), rows)
        return len(rows)

    async def list_by_document_version_id(
        self, document_version_id: UUID
    ) -> list[KnowledgeChunk]:
        # 固定按 chunk_index 排序，保证读取顺序与切分输出顺序一致。
        statement = (
            select(KnowledgeChunk)
            .where(KnowledgeChunk.document_version_id == document_version_id)
            .order_by(KnowledgeChunk.chunk_index)
        )
        result = await self.session.execute(statement)
        return list(result.scalars().all())

    async def delete_by_document_version_id(self, document_version_id: UUID) -> int:
        # 仅提供显式删除能力；普通版本重试不能无条件清理已有 Chunk。
        statement = delete(KnowledgeChunk).where(
            KnowledgeChunk.document_version_id == document_version_id
        )
        result = await self.session.execute(statement)
        return result.rowcount or 0
