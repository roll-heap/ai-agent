from datetime import datetime
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from learning_companion.infrastructure.persistence.database.model import KnowledgeAsset, KnowledgeDocument, KnowledgeDocumentVersion



class KnowledgeDocumentVersionRepository:
    """知识文档版本数据访问层。"""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(self, version: KnowledgeDocumentVersion,) -> KnowledgeDocumentVersion:
        """创建文档版本。"""
        self.session.add(version)
        await self.session.flush()
        return version

    async def get_by_id_and_user_id(self, version_id: UUID, document_id: UUID, user_id: str,) -> KnowledgeDocumentVersion | None:
        """根据版本 ID、文档 ID 和用户 ID 查询版本。"""
        statement = (
            select(KnowledgeDocumentVersion)
            .join(KnowledgeDocument, KnowledgeDocument.id == KnowledgeDocumentVersion.document_id,)
            .join(KnowledgeAsset, KnowledgeAsset.id == KnowledgeDocument.asset_id,)
            .where(KnowledgeDocumentVersion.id == version_id, KnowledgeDocumentVersion.document_id == document_id, KnowledgeAsset.user_id == user_id)
        )
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def get_by_number(self, document_id: UUID, user_id: str, version: int,) -> KnowledgeDocumentVersion | None:
        """根据文档 ID 和版本号查询历史版本。"""
        statement = (select(KnowledgeDocumentVersion)
            .join(KnowledgeDocument, KnowledgeDocument.id == KnowledgeDocumentVersion.document_id,)
            .join(KnowledgeAsset, KnowledgeAsset.id == KnowledgeDocument.asset_id,)
            .where(KnowledgeDocumentVersion.document_id == document_id, KnowledgeDocumentVersion.version == version, KnowledgeAsset.user_id == user_id))
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def get_current_version(self, document: KnowledgeDocument,) -> KnowledgeDocumentVersion | None:
        """根据文档当前版本号和版本 ID 查询当前版本。"""
        if document.current_version is None or document.current_version_id is None:
            return None

        statement = select(KnowledgeDocumentVersion).where(
            KnowledgeDocumentVersion.id == document.current_version_id,
            KnowledgeDocumentVersion.document_id == document.id,
            KnowledgeDocumentVersion.version == document.current_version,
        )
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def list_versions(self, document_id: UUID, user_id: str,) -> list[KnowledgeDocumentVersion]:
        """查询文档的全部历史版本，按版本号倒序排列。"""
        statement = (
            select(KnowledgeDocumentVersion)
            .join(KnowledgeDocument, KnowledgeDocument.id == KnowledgeDocumentVersion.document_id,)
            .join(KnowledgeAsset, KnowledgeAsset.id == KnowledgeDocument.asset_id,)
            .where(KnowledgeDocumentVersion.document_id == document_id, KnowledgeAsset.user_id == user_id,)
            .order_by(KnowledgeDocumentVersion.version.desc())
        )
        result = await self.session.execute(statement)
        return list(result.scalars().all())

    async def update_processing_result(self, version: KnowledgeDocumentVersion, *, processing_status: str, parsed_structure: dict, processing_error: str | None, processed_at: datetime | None,) -> KnowledgeDocumentVersion:
        """
        更新版本解析处理结果。

        版本的原始资料信息和版本号不在此方法中修改。
        """
        version.processing_status = processing_status
        version.parsed_structure = parsed_structure
        version.processing_error = processing_error
        version.processed_at = processed_at
        await self.session.flush()
        return version

    async def update_processing_status(self, version_id: UUID, document_id: UUID, user_id: str, processing_status: str, processing_error: str | None = None,) -> KnowledgeDocumentVersion | None:
        """按用户归属更新版本处理状态和错误信息。"""
        statement = (
            update(KnowledgeDocumentVersion).where(
                KnowledgeDocumentVersion.id == version_id,
                KnowledgeDocumentVersion.document_id == document_id,
                KnowledgeDocumentVersion.document_id.in_(
                    select(KnowledgeDocument.id)
                    .join(KnowledgeAsset, KnowledgeAsset.id == KnowledgeDocument.asset_id)
                    .where(KnowledgeAsset.user_id == user_id)
                )
            ).values(processing_status=processing_status, processing_error=processing_error)
            .returning(KnowledgeDocumentVersion)
        )
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()