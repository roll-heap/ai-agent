from learning_companion.tools.catalog import ToolCatalog
from learning_companion.tools.execution import InternalToolExecutor, HandlerContext
from learning_companion.tools.execution.exceptions import ToolNotAvailableError, ToolNotDisclosedError, \
    ToolVersionMismatchError, ToolPermissionDeniedError
from learning_companion.tools.search.tool_search import ToolExecutionSession


class ToolDispatcher:
    """
    工具统一调度器。

    Dispatcher 本身不持有请求级数据库 Session。
    ToolCatalog 在每次 dispatch 时由调用方传入。

    当前工程还没有完整的工具权限服务。
    """

    def __init__(self, internal_executor:InternalToolExecutor):
        self.internal_executor=internal_executor

    async def dispatch(self, *, tool_name:str, arguments:dict, catalog:ToolCatalog, execution_session:ToolExecutionSession, context:HandlerContext):
        tool = await catalog.get_by_name(tool_name)
        if tool is None:
            raise ToolNotAvailableError("工具不存在")
        if tool.status != "active":
            raise ToolNotAvailableError("工具当前不可用")
        disclosed_version = execution_session.get_disclosed_version(tool.id)
        if disclosed_version is None:
            raise ToolNotDisclosedError("工具尚未披露，请先搜索工具")
        if disclosed_version != tool.version:
            raise ToolVersionMismatchError("工具定义已更新，请重新搜索工具")
        # 当前工程还没有形成独立的工具授权服务。
        if tool.required_permissions:
            raise ToolPermissionDeniedError("当前工具存在未接入的权限要求")

        return await self.internal_executor.execute(tool=tool, arguments=arguments, context=context)