from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from learning_companion.infrastructure.persistence.database.model import KnowledgeAsset


class KnowledgeAssetRepository:
    """知识资产数据访问层。"""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(self, asset: KnowledgeAsset) -> KnowledgeAsset:
        """创建知识资产。"""
        self.session.add(asset)
        # 这里只是将asset刷新到数据库，还未提交事务，其他事务不可见,又dependence.py中的session统一提交
        await self.session.flush()
        return asset

    async def get_by_id_and_user_id(self, asset_id: UUID, user_id: str,) -> KnowledgeAsset | None:
        """根据资产 ID 和用户 ID 查询资产。"""
        statement = select(KnowledgeAsset).where(KnowledgeAsset.id == asset_id, KnowledgeAsset.user_id == user_id)
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def list_by_user_id(self, user_id: str, status: str | None = None) -> list[KnowledgeAsset]:
        """查询用户的知识资产列表，可按生命周期状态过滤。"""
        statement = select(KnowledgeAsset).where(KnowledgeAsset.user_id == user_id)
        if status is not None:
            statement = statement.where(KnowledgeAsset.status == status)
        statement = statement.order_by(KnowledgeAsset.updated_at.desc(), KnowledgeAsset.created_at.desc(),)
        result = await self.session.execute(statement)
        return list(result.scalars().all())

    async def lock_by_id_and_user_id(self, asset_id: UUID, user_id: str,) -> KnowledgeAsset | None:
        """根据资产 ID 和用户 ID 锁定资产记录。"""
        statement = (select(KnowledgeAsset).where(KnowledgeAsset.id == asset_id, KnowledgeAsset.user_id == user_id,)
            .with_for_update()
            # 锁定这一行，并且强制用数据库最新数据刷新当前 Session 里已经存在的对象
            .execution_options(populate_existing=True))
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def update(self, asset: KnowledgeAsset, *, title: str, description: str | None, asset_type: str,) -> KnowledgeAsset:
        """更新资产基本信息。"""
        asset.title = title
        asset.description = description
        asset.asset_type = asset_type
        await self.session.flush()
        return asset

    async def update_status(self, asset: KnowledgeAsset, status: str,) -> KnowledgeAsset:
        """更新资产生命周期状态。"""
        asset.status = status
        await self.session.flush()
        return asset