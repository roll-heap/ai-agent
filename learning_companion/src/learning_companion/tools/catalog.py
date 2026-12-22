from uuid import UUID

from learning_companion.infrastructure.persistence.database.model import Tool
from learning_companion.infrastructure.persistence.repository.tool_repository import (
    ToolRepository,
)


class ToolCatalog:
    """
    Agent 工具目录。

    为 Tool Search 和 Tool Dispatcher 提供统一的工具定义查询接口。
    不负责工具检索排序、披露状态、权限校验和工具执行。
    """

    def __init__(self, repository: ToolRepository):
        self.repository = repository

    async def get_by_id(self, tool_id: UUID) -> Tool | None:
        """根据工具 ID 获取工具定义。"""
        return await self.repository.get_by_id(tool_id)

    async def get_by_name(self, name: str) -> Tool | None:
        """根据工具名称获取工具定义。"""
        return await self.repository.get_by_name(name)

    async def list_active(self) -> list[Tool]:
        """获取所有启用状态的工具定义。"""
        return await self.repository.list_by_status("active")
