from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from learn_partner.infrastructure.persistence.database.model import KnowledgeAsset


class KnowledgeAssetRepository:
    """知识资产数据访问层；不管理事务生命周期。"""

    # 共享上层注入的 Session；Repository 只 flush，不提交或回滚事务。
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(self, asset: KnowledgeAsset) -> KnowledgeAsset:
        self.session.add(asset)
        await self.session.flush()
        return asset

    async def get_by_id_and_user_id(
        self, asset_id: UUID, user_id: str
    ) -> KnowledgeAsset | None:
        statement = select(KnowledgeAsset).where(
            KnowledgeAsset.id == asset_id,
            KnowledgeAsset.user_id == user_id,
        )
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def lock_by_id_and_user_id(
        self, asset_id: UUID, user_id: str
    ) -> KnowledgeAsset | None:
        # 锁定资产行，用于串行化资产归档与其下游文档写操作。
        statement = (
            select(KnowledgeAsset)
            .where(KnowledgeAsset.id == asset_id, KnowledgeAsset.user_id == user_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def list_by_user_id(self, user_id: str) -> list[KnowledgeAsset]:
        statement = (
            select(KnowledgeAsset)
            .where(KnowledgeAsset.user_id == user_id)
            .order_by(KnowledgeAsset.updated_at.desc(), KnowledgeAsset.id)
        )
        result = await self.session.execute(statement)
        return list(result.scalars().all())

    async def update(self, asset: KnowledgeAsset, **fields) -> KnowledgeAsset:
        # 仅更新调用方明确传入的字段，事务提交由上层边界负责。
        for field, value in fields.items():
            setattr(asset, field, value)
        await self.session.flush()
        return asset
