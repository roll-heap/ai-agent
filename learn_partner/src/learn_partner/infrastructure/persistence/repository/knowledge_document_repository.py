from uuid import UUID

from sqlalchemy import exists, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from learn_partner.infrastructure.persistence.database.model import (
    KnowledgeAsset,
    KnowledgeDocument,
    KnowledgeDocumentVersion,
)


class KnowledgeDocumentRepository:
    """知识文档数据访问层；用户归属查询通过所属资产校验。"""

    # 共享调用方 Session；事务生命周期不由 Repository 管理。
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(self, document: KnowledgeDocument) -> KnowledgeDocument:
        self.session.add(document)
        await self.session.flush()
        return document

    async def get_by_id_and_user_id(
        self, document_id: UUID, user_id: str
    ) -> KnowledgeDocument | None:
        # 通过所属资产的 user_id 校验文档归属，避免仅凭 document_id 越权访问。
        statement = (
            select(KnowledgeDocument)
            .join(KnowledgeAsset, KnowledgeAsset.id == KnowledgeDocument.asset_id)
            .where(
                KnowledgeDocument.id == document_id,
                KnowledgeAsset.user_id == user_id,
            )
        )
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def lock_by_id_and_user_id(
        self, document_id: UUID, user_id: str
    ) -> KnowledgeDocument | None:
        statement = (
            select(KnowledgeDocument)
            .join(KnowledgeAsset, KnowledgeAsset.id == KnowledgeDocument.asset_id)
            .where(
                KnowledgeDocument.id == document_id,
                KnowledgeAsset.user_id == user_id,
            )
            # 只锁文档行；跨实体写操作的 Asset → Document 顺序由 Service 保证。
            .with_for_update(of=KnowledgeDocument)
            .execution_options(populate_existing=True)
        )
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def list_by_asset_id(self, asset_id: UUID) -> list[KnowledgeDocument]:
        statement = (
            select(KnowledgeDocument)
            .where(KnowledgeDocument.asset_id == asset_id)
            .order_by(KnowledgeDocument.updated_at.desc(), KnowledgeDocument.id)
        )
        result = await self.session.execute(statement)
        return list(result.scalars().all())

    async def advance_current_version(
        self,
        document_id: UUID,
        version: int,
        version_id: UUID,
    ) -> KnowledgeDocument | None:
        """仅允许同一文档内的 ready 版本单调推进当前版本指针。"""
        # 目标版本必须属于该文档且已 ready，不能激活处理中或其他文档的版本。
        ready_version_exists = exists(
            select(1).where(
                KnowledgeDocumentVersion.id == version_id,
                KnowledgeDocumentVersion.document_id == document_id,
                KnowledgeDocumentVersion.version == version,
                KnowledgeDocumentVersion.processing_status == "ready",
            )
        )
        statement = (
            update(KnowledgeDocument)
            .where(
                KnowledgeDocument.id == document_id,
                # 条件更新保证版本号只增不减，迟到完成的旧版本不会覆盖新版本。
                or_(
                    KnowledgeDocument.current_version.is_(None),
                    KnowledgeDocument.current_version < version,
                ),
                ready_version_exists,
            )
            # 两个指针字段在同一条 SQL 中更新，避免出现不匹配的中间状态。
            .values(current_version=version, current_version_id=version_id)
            .returning(KnowledgeDocument)
        )
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def update(self, document: KnowledgeDocument, **fields) -> KnowledgeDocument:
        for field, value in fields.items():
            setattr(document, field, value)
        await self.session.flush()
        return document
