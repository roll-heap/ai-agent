from learn_partner.tools.catalog import ToolCatalog
from learn_partner.tools.execution import InternalToolExecutor, HandlerContext
from learn_partner.tools.execution.exceptions import ToolNotAvailableError, ToolNotDisclosedError, \
    ToolVersionMismatchError, ToolPermissionDeniedError
from learn_partner.tools.search.tool_search import ToolExecutionSession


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
        detailed_version = execution_session.get_detailed_version(tool.id)
        if detailed_version is None:
            raise ToolNotDisclosedError("工具完整定义尚未披露，请先调用 search_tools 搜索，再调用 get_tool_detail 获取详情")
        if detailed_version != tool.version:
            raise ToolVersionMismatchError("工具定义已更新，请重新搜索并获取详情")
        # 当前工程还没有形成独立的工具授权服务。
        if tool.required_permissions:
            raise ToolPermissionDeniedError("当前工具存在未接入的权限要求")

        return await self.internal_executor.execute(tool=tool, arguments=arguments, context=context)