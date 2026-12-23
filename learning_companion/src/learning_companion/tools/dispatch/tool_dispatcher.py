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
    现阶段 8 个内置工具的 required_permissions 都为空，因此可以按当前配置执行。
    以后如果通过 SQL 给工具配置了权限标识，必须先接入真正的授权校验，
    不能只判断配置是否为空就认为完成了权限管理。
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
        # V1 初始化的 8 个工具 required_permissions 均为空。
        # 非空权限要求不能默认放行。
        if tool.required_permissions:
            raise ToolPermissionDeniedError("当前工具存在未接入的权限要求")

        return await self.internal_executor.execute(tool=tool, arguments=arguments, context=context)