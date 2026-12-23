import json
from typing import Any

from langchain_core.messages import ToolMessage
from langchain_core.tools import tool
from langgraph.prebuilt import ToolRuntime
from langgraph.types import Command
from loguru import logger

from learning_companion.agent.context import ToolContext
from learning_companion.infrastructure.logging_decorator import log
from learning_companion.tools.catalog import ToolCatalog
from learning_companion.tools.dispatch.tool_dispatcher import ToolDispatcher
from learning_companion.tools.execution import HandlerContext
from learning_companion.tools.search.tool_search import (
    ToolExecutionSession,
    ToolSearch,
)


def _get_context(runtime: ToolRuntime[ToolContext]) -> ToolContext:
    return runtime.context


def _build_handler_context(runtime: ToolRuntime[ToolContext]) -> HandlerContext:
    context = _get_context(runtime)
    return HandlerContext(
        user_id=context["user_id"],
        session=context["session"],
        conversation_id=context["conversation_id"],
        user_message=context.get("user_message"),
        state={
            "pending_learning_plan": runtime.state.get(
                "pending_learning_plan"
            )
        },
    )


def _build_command(runtime: ToolRuntime[ToolContext], content: str, state_updates=(),) -> Command:
    update = {
        "messages": [
            ToolMessage(
                content=content,
                tool_call_id=runtime.tool_call_id,
            )
        ]
    }
    allowed_keys = {"pending_learning_plan",}
    for state_update in state_updates:
        if state_update.key not in allowed_keys:
            raise ValueError(f"不允许修改 LangGraph State：{state_update.key}")
        update[state_update.key] = state_update.value

    return Command(update=update)


def create_model_tools(tool_search: ToolSearch, tool_dispatcher: ToolDispatcher):
    """
    创建两个固定模型工具入口。

    tool_search 和 tool_dispatcher 是应用级无状态服务。
    ToolCatalog 和 ToolExecutionSession 从 Runtime Context 获取。
    """

    @tool("search_tools")
    @log
    async def search_tools(query: str, runtime: ToolRuntime[ToolContext]) -> str:
        """
        根据当前用户任务搜索可用业务工具。

        必须先搜索工具，再调用具体业务工具。
        搜索结果包含工具名称、完整说明和参数 Schema。
        """
        context = _get_context(runtime)
        catalog:ToolCatalog = context["tool_catalog"]
        execution_session: ToolExecutionSession = context["tool_execution_session"]
        results = await tool_search.search(query=query, catalog=catalog, execution_session=execution_session)
        if not results:
            response = {"success": True, "found": False, "tools": [], "message": "没有找到匹配的工具。",}
        else:
            response = {"success": True, "found": True, "tools": results,}
        return json.dumps(response, ensure_ascii=False)

    @tool("call_tool")
    @log
    async def call_tool(name: str, arguments: dict[str, Any], runtime: ToolRuntime[ToolContext]):
        """
        调用已经通过 search_tools 披露的业务工具。

        name 为数据库中的工具名称。
        arguments 必须严格遵循搜索结果中的 input_schema。
        """
        context = _get_context(runtime)
        catalog:ToolCatalog = context["tool_catalog"]
        execution_session: ToolExecutionSession = context["tool_execution_session"]
        try:
            result = await tool_dispatcher.dispatch(
                tool_name=name,
                arguments=arguments,
                catalog=catalog,
                execution_session=execution_session,
                context=_build_handler_context(runtime),
            )
            response = {"success": result.success, "data": result.data, "error": result.error,}
            return _build_command(
                runtime=runtime,
                content=json.dumps(response, ensure_ascii=False, default=str),
                state_updates=result.state_updates,
            )

        except Exception as e:
            logger.exception("call_tool工具执行失败,user_id:{}, conversation_id:{},失败信息：{}", context["user_id"], context["conversation_id"], str(e))
            # 不把 str(exc) 直接返回给模型，避免数据库错误、内部路径等实现细节泄露。
            response = {"success": False, "error": "工具执行失败，请稍后重试。"}
            return _build_command(
                runtime=runtime,
                content=json.dumps(response, ensure_ascii=False)
            )

    return [search_tools, call_tool]