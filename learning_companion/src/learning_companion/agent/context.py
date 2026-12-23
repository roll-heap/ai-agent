from typing import TypedDict, NotRequired
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from learning_companion.tools.catalog import ToolCatalog
from learning_companion.tools.dispatch.tool_dispatcher import ToolDispatcher
from learning_companion.tools.search.tool_search import ToolExecutionSession, ToolSearch


class ToolContext(TypedDict):
    """
    可信的运行时上下文，不暴露给模型作为工具参数
    这里将用户身份和数据库 Session 作为 Graph 的运行时上下文。
    模型只能生成工具业务参数，例如 title、description、target_date，不能指定 user_id
    """
    user_id:str
    session:AsyncSession
    conversation_id:UUID
    # 当前用户原始消息，可选，兼容其他 Graph 调用入口
    user_message: NotRequired[str]
    # 请求级工具依赖
    tool_catalog: ToolCatalog
    tool_execution_session: ToolExecutionSession

    # 应用级无状态服务
    tool_search:ToolSearch
    tool_dispatcher: ToolDispatcher