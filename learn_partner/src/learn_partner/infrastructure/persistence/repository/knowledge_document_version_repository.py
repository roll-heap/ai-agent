from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from learn_partner.infrastructure.persistence.database.model import KnowledgeDocumentVersion


class KnowledgeDocumentVersionRepository:
    """知识文档版本数据访问层；状态迁移通过条件更新实现。"""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(self, version: KnowledgeDocumentVersion) -> KnowledgeDocumentVersion:
        self.session.add(version)
        await self.session.flush()
        return version

    async def get_by_id(self, version_id: UUID) -> KnowledgeDocumentVersion | None:
        statement = select(KnowledgeDocumentVersion).where(KnowledgeDocumentVersion.id == version_id)
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def get_by_document_and_version(
        self,
        document_id: UUID,
        version: int,
    ) -> KnowledgeDocumentVersion | None:
        statement = select(KnowledgeDocumentVersion).where(
            KnowledgeDocumentVersion.document_id == document_id,
            KnowledgeDocumentVersion.version == version,
        )
        result = await self.session.execute(statement)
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

    async def get_by_document_and_storage_key(
        self,
        document_id: UUID,
        storage_key: str,
    ) -> KnowledgeDocumentVersion | None:
        """用于上传幂等重放时定位已经提交的文档版本。"""
        statement = select(KnowledgeDocumentVersion).where(
            KnowledgeDocumentVersion.document_id == document_id,
            KnowledgeDocumentVersion.storage_key == storage_key,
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

    async def get_latest_version_number(self, document_id: UUID) -> int:
        statement = select(func.max(KnowledgeDocumentVersion.version)).where(
            KnowledgeDocumentVersion.document_id == document_id
        )
        result = await self.session.execute(statement)
        return result.scalar_one() or 0

    async def update_processing_status(
        self,
        version_id: UUID,
        expected_status: str | Sequence[str],
        new_status: str,
        processing_error: str | None = None,
    ) -> KnowledgeDocumentVersion | None:
        expected = [expected_status] if isinstance(expected_status, str) else list(expected_status)
        statement = (
            update(KnowledgeDocumentVersion)
            .where(
                KnowledgeDocumentVersion.id == version_id,
                KnowledgeDocumentVersion.processing_status.in_(expected),
            )
            .values(processing_status=new_status, processing_error=processing_error)
            .returning(KnowledgeDocumentVersion)
        )
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def mark_ready(self, version_id: UUID) -> KnowledgeDocumentVersion | None:
        statement = (
            update(KnowledgeDocumentVersion)
            .where(
                KnowledgeDocumentVersion.id == version_id,
                KnowledgeDocumentVersion.processing_status == "chunking",
            )
            .values(
                processing_status="ready",
                processing_error=None,
                processed_at=func.now(),
            )
            .returning(KnowledgeDocumentVersion)
        )
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def mark_failed(
        self,
        version_id: UUID,
        expected_status: str | Sequence[str],
        processing_error: str,
    ) -> KnowledgeDocumentVersion | None:
        return await self.update_processing_status(
            version_id=version_id,
            expected_status=expected_status,
            new_status="failed",
            processing_error=processing_error,
        )
