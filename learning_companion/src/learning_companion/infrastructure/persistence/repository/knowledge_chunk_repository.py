from uuid import UUID

from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession

from learning_companion.infrastructure.persistence.database.model import (
    KnowledgeAsset,
    KnowledgeDocument,
    KnowledgeDocumentVersion,
    KnowledgeChunk,
)


class KnowledgeChunkRepository:
    """知识 Chunk 数据访问层。"""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def create_many(self, chunks: list[KnowledgeChunk],) -> list[KnowledgeChunk]:
        """批量创建 Chunk。"""
        if not chunks:
            return []
        self.session.add_all(chunks)
        await self.session.flush()
        return chunks

    async def get_by_id_and_user_id(self, chunk_id: UUID, user_id: str,) -> KnowledgeChunk | None:
        """根据 Chunk ID 和用户 ID 查询 Chunk。"""
        statement = (
            select(KnowledgeChunk)
            .join(KnowledgeDocumentVersion, KnowledgeDocumentVersion.id == KnowledgeChunk.document_version_id)
            .join(KnowledgeDocument, KnowledgeDocument.id == KnowledgeDocumentVersion.document_id)
            .join(KnowledgeAsset, KnowledgeAsset.id == KnowledgeDocument.asset_id)
            .where(KnowledgeChunk.id == chunk_id, KnowledgeAsset.user_id == user_id)
        )
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def list_by_document_version(self, document_version_id: UUID, user_id: str,) -> list[KnowledgeChunk]:
        """查询指定文档版本下的全部 Chunk，按切片顺序排列。"""
        statement = (
            select(KnowledgeChunk)
            .join(KnowledgeDocumentVersion, KnowledgeDocumentVersion.id == KnowledgeChunk.document_version_id,)
            .join(KnowledgeDocument, KnowledgeDocument.id == KnowledgeDocumentVersion.document_id,)
            .join(KnowledgeAsset, KnowledgeAsset.id == KnowledgeDocument.asset_id,)
            .where(KnowledgeChunk.document_version_id == document_version_id, KnowledgeAsset.user_id == user_id,)
            .order_by(KnowledgeChunk.chunk_index.asc())
        )
        result = await self.session.execute(statement)
        return list(result.scalars().all())

    async def delete_by_document_version(self, document_version_id: UUID, user_id: str,) -> int:
        """
        删除指定文档版本下的全部 Chunk。

        返回实际删除的记录数量。
        """
        statement = (
            delete(KnowledgeChunk)
            .where(KnowledgeChunk.document_version_id == document_version_id, KnowledgeChunk.document_version_id.in_(
                    select(KnowledgeDocumentVersion.id)
                    .join(KnowledgeDocument, KnowledgeDocument.id == KnowledgeDocumentVersion.document_id,)
                    .join(KnowledgeAsset, KnowledgeAsset.id == KnowledgeDocument.asset_id,)
                    .where(KnowledgeAsset.user_id == user_id)
                )
            )
        )
        result = await self.session.execute(statement)
        return result.rowcount or 0