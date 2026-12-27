from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from learn_partner.infrastructure.persistence.database.model import Tool


class ToolRepository:
    """Agent 工具定义只读数据访问层。"""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_id(self, tool_id: UUID) -> Tool | None:
        """根据工具 ID 查询工具定义。"""
        statement = (
            select(Tool)
            .where(Tool.id == tool_id)
            .execution_options(populate_existing=True)
        )

        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def get_by_name(self, name: str) -> Tool | None:
        """根据工具名称查询工具定义。"""
        statement = (
            select(Tool)
            .where(Tool.name == name)
            .execution_options(populate_existing=True)
        )

        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def list_by_status(self, status: str) -> list[Tool]:
        """根据工具状态查询工具定义列表。"""
        statement = (
            select(Tool)
            .where(Tool.status == status)
            .order_by(Tool.category, Tool.name)
            .execution_options(populate_existing=True)
        )

        result = await self.session.execute(statement)
        return list(result.scalars().all())
