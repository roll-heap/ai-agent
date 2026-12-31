from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from learn_partner.infrastructure.persistence.database.model import KnowledgeDocumentVersion


class KnowledgeDocumentVersionRepository:
    """知识文档版本数据访问层；状态迁移通过条件更新实现。"""

    # 只负责数据访问与 flush；事务边界由上层统一控制。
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

    async def get_by_document_and_version(self, document_id: UUID, version: int) -> KnowledgeDocumentVersion | None:
        statement = select(KnowledgeDocumentVersion).where(
            KnowledgeDocumentVersion.document_id == document_id,
            KnowledgeDocumentVersion.version == version,
        )
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()


    async def get_by_document_and_storage_key(
        self,
        document_id: UUID,
        storage_key: str,
    ) -> KnowledgeDocumentVersion | None:
        """
        根据文档 ID 和存储对象 Key 查询版本。

        用于上传请求幂等处理：
        当 UploadIntent 已经 committed，但 HTTP 响应丢失时，
        可以通过 storage_key 找回原来创建的 DocumentVersion。
        """
        statement = select(KnowledgeDocumentVersion).where(
            KnowledgeDocumentVersion.document_id == document_id,
            KnowledgeDocumentVersion.storage_key == storage_key,
        )
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()


    async def get_by_id_and_document_id(self, version_id: UUID, document_id: UUID) -> KnowledgeDocumentVersion | None:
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

    # 调用方必须先锁定所属 Document；MAX 查询本身不能防止并发分配重复版本号。
    async def get_latest_version_number(self, document_id: UUID) -> int:
        statement = select(func.max(KnowledgeDocumentVersion.version)).where(
            KnowledgeDocumentVersion.document_id == document_id
        )
        result = await self.session.execute(statement)
        return result.scalar_one() or 0

    async def update_processing_status(self, version_id: UUID, expected_status: str | Sequence[str], new_status: str, processing_error: str | None = None,) -> KnowledgeDocumentVersion | None:
        # expected_status 条件更新可避免过期 Worker 覆盖已经发生的状态迁移。
        expected = [expected_status] if isinstance(expected_status, str) else list(expected_status)
        statement = (
            update(KnowledgeDocumentVersion)
            .where(
                KnowledgeDocumentVersion.id == version_id,
                KnowledgeDocumentVersion.processing_status.in_(expected),
            ).values(processing_status=new_status, processing_error=processing_error)
            .returning(KnowledgeDocumentVersion)
        )
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def mark_ready(self, version_id: UUID) -> KnowledgeDocumentVersion | None:
        statement = (
            update(KnowledgeDocumentVersion)
            .where(
                KnowledgeDocumentVersion.id == version_id,
                # 只有切分阶段完成后才能进入 ready。
                KnowledgeDocumentVersion.processing_status == "chunking",
            ).values(
                processing_status="ready",
                processing_error=None,
                # 使用数据库时间，避免依赖应用服务器时钟。
                processed_at=func.now(),
            ).returning(KnowledgeDocumentVersion)
        )
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def mark_failed(self, version_id: UUID, expected_status: str | Sequence[str], processing_error: str,) -> KnowledgeDocumentVersion | None:
        return await self.update_processing_status(
            version_id=version_id,
            expected_status=expected_status,
            new_status="failed",
            processing_error=processing_error,
        )
