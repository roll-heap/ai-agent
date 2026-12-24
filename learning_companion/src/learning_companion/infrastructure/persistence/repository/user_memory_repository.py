from uuid import UUID

from sqlalchemy import select, update, func, or_
from sqlalchemy.ext.asyncio import AsyncSession

from learning_companion.infrastructure.persistence.database.model import UserMemory, UserMemoryVersion


class UserMemoryRepository:
    """
    用户记忆数据访问层
    """

    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_business_key(self, user_id:str, memory_type:str, memory_key:str) -> UserMemory|None:
        """
        根据用户和业务键查下记忆
        :return:
        """
        statement = select(UserMemory).where(
            UserMemory.user_id == user_id,
            UserMemory.memory_type == memory_type,
            UserMemory.memory_key == memory_key
        )
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def list_user_memory(self, user_id: str) -> list[UserMemoryVersion]:
        """查询当前用户所有有效记忆的当前版本"""
        statement = (
            select(UserMemoryVersion)
            .join(UserMemory, UserMemory.id == UserMemoryVersion.memory_id)
            .where(
                UserMemory.user_id == user_id,
                UserMemory.status == "active",
                UserMemoryVersion.id == UserMemory.current_version_id,
                UserMemoryVersion.version == UserMemory.current_version,
                or_(
                    UserMemory.expires_at.is_(None),
                    UserMemory.expires_at > func.now(),
                ),
            )
        )
        result = await self.session.execute(statement)
        return list(result.scalars().all())

    async def get_by_id_and_user_id(self, memory_id:UUID, user_id:str) -> UserMemory|None:
        """根据记忆ID和用户ID查记忆"""
        statement = select(UserMemory).where(UserMemory.id==memory_id, UserMemory.user_id==user_id)
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def lock_by_id_and_user_id(self, memory_id:UUID, user_id:str) -> UserMemory|None:
        """根据记忆 ID 和用户 ID 锁定记忆主记录"""
        statement = (select(UserMemory).where(UserMemory.id == memory_id, UserMemory.user_id == user_id)
                     .with_for_update()
                     # 锁定这一行，并且强制用数据库最新数据刷新当前 Session 里已经存在的对象。
                     .execution_options(populate_existing=True))
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def lock_by_business_key(self, user_id:str, memory_type:str, memory_key:str) -> UserMemory|None:
        """根据用户和业务锁定记忆主记录"""
        statement = (select(UserMemory).where(
            UserMemory.user_id == user_id,
            UserMemory.memory_type == memory_type,
            UserMemory.memory_key == memory_key
        ).with_for_update()
         # 锁定这一行，并且强制用数据库最新数据刷新当前 Session 里已经存在的对象。
         .execution_options(populate_existing=True))
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def get_current_version(self, memory:UserMemory) -> UserMemoryVersion|None:
        """获取并校验记忆当前版本"""
        statement = select(UserMemoryVersion).where(
            UserMemoryVersion.id == memory.current_version_id,
            UserMemoryVersion.memory_id==memory.id,
            UserMemoryVersion.version==memory.current_version
        )
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def get_version_by_id(self, user_id:str, memory_id:UUID, version_id:UUID) -> UserMemoryVersion|None:
        """根据记忆 ID 和版本记录 ID 查询历史版本"""
        statement = (select(UserMemoryVersion).join(
            UserMemory, UserMemory.id == UserMemoryVersion.memory_id
        ).where(
            UserMemory.user_id == user_id,
            UserMemory.id == memory_id,
            UserMemoryVersion.id == version_id,
        ))
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def get_version_by_number(self, user_id:str, memory_id: UUID, version: int,) -> UserMemoryVersion | None:
        """根据记忆 ID 和版本号查询历史版本"""
        statement = (select(UserMemoryVersion).join(
            UserMemory, UserMemory.id == UserMemoryVersion.memory_id
        )
        .where(
            UserMemory.user_id == user_id,
            UserMemory.id == memory_id,
            UserMemoryVersion.version == version,
        ))
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def list_versions(self, user_id:str, memory_id: UUID,) -> list[UserMemoryVersion]:
        """查询记忆的全部历史版本"""
        statement = (select(UserMemoryVersion).join(
            UserMemory, UserMemory.id == UserMemoryVersion.memory_id
        ).where(
            UserMemory.user_id == user_id,
            UserMemory.id == memory_id
        ).order_by(UserMemoryVersion.version.desc()))
        result = await self.session.execute(statement)
        return list(result.scalars().all())

    async def create_memory(self, memory: UserMemory,) -> UserMemory:
        """创建记忆主记录"""
        self.session.add(memory)
        await self.session.flush()
        return memory

    async def create_version(self, version: UserMemoryVersion,) -> UserMemoryVersion:
        """创建不可变记忆版本"""
        self.session.add(version)
        await self.session.flush()
        return version

    async def advance_current_version(self, memory: UserMemory, expected_version: int, expected_version_id: UUID, new_version: int, new_version_id: UUID,) -> UserMemory | None:
        """
        使用乐观锁推进当前版本指针。

        只有当前版本号和版本 ID 均符合预期时才允许更新。
        返回 None 表示版本指针已发生变化。
        """
        statement = (update(UserMemory).where(
                UserMemory.id == memory.id,
                UserMemory.user_id == memory.user_id,
                UserMemory.current_version == expected_version,
                UserMemory.current_version_id == expected_version_id,
            ).values(
                current_version=new_version,
                current_version_id=new_version_id,
                updated_at=func.now(),
            ).returning(UserMemory))
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def update_status(self, memory: UserMemory, expected_version: int, expected_version_id: UUID, status: str,) -> UserMemory | None:
        """
        在当前版本指针未变化的前提下更新生命周期状态。
        不创建新的记忆内容版本。
        """
        statement = (update(UserMemory).where(
                UserMemory.id == memory.id,
                UserMemory.user_id == memory.user_id,
                UserMemory.current_version == expected_version,
                UserMemory.current_version_id == expected_version_id,
            ).values(
                status=status,
                updated_at=func.now(),
            ).returning(UserMemory))
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

