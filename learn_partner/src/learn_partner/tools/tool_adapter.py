import json
from typing import Any
from uuid import UUID

from langchain_core.messages import ToolMessage
from langchain_core.tools import tool
from langgraph.prebuilt import ToolRuntime
from langgraph.types import Command
from loguru import logger

from learn_partner.agent.context import ToolContext
from learn_partner.infrastructure.logging_decorator import log
from learn_partner.tools.catalog import ToolCatalog
from learn_partner.tools.dispatch.tool_dispatcher import ToolDispatcher
from learn_partner.tools.execution import HandlerContext
from learn_partner.tools.execution.exceptions import (
    ToolNotAvailableError,
    ToolNotDisclosedError,
    ToolParameterValidationError,
    ToolPermissionDeniedError,
    ToolVersionMismatchError,
)
from learn_partner.tools.search.tool_search import (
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


def _build_command(
    runtime: ToolRuntime[ToolContext],
    content: str,
    state_updates=(),
) -> Command:
    update = {
        "messages": [
            ToolMessage(
                content=content,
                tool_call_id=runtime.tool_call_id,
            )
        ]
    }
    allowed_keys = {"pending_learning_plan"}
    for state_update in state_updates:
        if state_update.key not in allowed_keys:
            raise ValueError(f"不允许修改 LangGraph State：{state_update.key}")
        update[state_update.key] = state_update.value

    return Command(update=update)


def create_model_tools(tool_search: ToolSearch, tool_dispatcher: ToolDispatcher):
    """
    创建三个固定模型工具入口。

    tool_search 和 tool_dispatcher 是应用级无状态服务。
    ToolCatalog 和 ToolExecutionSession 从 Runtime Context 获取。
    """

    @tool("search_tools")
    @log
    async def search_tools(query: str, runtime: ToolRuntime[ToolContext]) -> str:
        """
        第一级：根据当前用户任务搜索可用业务工具。

        只返回工具 ID、名称、分类、简短摘要和关键词。
        必须先搜索，再通过 get_tool_detail 获取完整定义。
        """
        context = _get_context(runtime)
        catalog: ToolCatalog = context["tool_catalog"]
        execution_session: ToolExecutionSession = context["tool_execution_session"]
        results = await tool_search.search(
            query=query,
            catalog=catalog,
            execution_session=execution_session,
        )
        if not results:
            response = {
                "success": True,
                "found": False,
                "tools": [],
                "message": "没有找到匹配的工具。",
            }
        else:
            response = {"success": True, "found": True, "tools": results}
        return json.dumps(response, ensure_ascii=False)

    @tool("get_tool_detail")
    @log
    async def get_tool_detail(
        tool_id: str,
        runtime: ToolRuntime[ToolContext],
    ) -> str:
        """
        第二级：获取本次搜索结果中某个工具的完整定义。

        只能查询本次 Graph invocation 已通过 search_tools 发现的工具。
        返回完整工具说明、参数 JSON Schema 和定义版本。
        获取详情不代表获得执行授权。
        """
        context = _get_context(runtime)
        catalog: ToolCatalog = context["tool_catalog"]
        execution_session: ToolExecutionSession = context["tool_execution_session"]

        try:
            parsed_tool_id = UUID(tool_id)
        except (TypeError, ValueError):
            response = {
                "success": False,
                "error": "工具 ID 格式无效，请使用 search_tools 返回的工具 ID。",
            }
            return json.dumps(response, ensure_ascii=False)

        try:
            tool_definition = await catalog.get_by_id(parsed_tool_id)
            if tool_definition is None or tool_definition.status != "active":
                response = {"success": False, "error": "工具不存在或当前不可用。"}
                return json.dumps(response, ensure_ascii=False)

            discovered_version = execution_session.get_discovered_version(
                tool_definition.id
            )
            if discovered_version is None:
                response = {
                    "success": False,
                    "error": "该工具未在本次会话搜索结果中发现，请先调用 search_tools。",
                }
                return json.dumps(response, ensure_ascii=False)

            if discovered_version != tool_definition.version:
                response = {
                    "success": False,
                    "error": "工具定义已更新，请重新调用 search_tools。",
                }
                return json.dumps(response, ensure_ascii=False)

            execution_session.disclose_detail(
                tool_definition.id,
                tool_definition.version,
            )
            response = {
                "success": True,
                "tool": {
                    "id": str(tool_definition.id),
                    "name": tool_definition.name,
                    "description": tool_definition.description,
                    "input_schema": tool_definition.input_schema,
                    "version": tool_definition.version,
                },
            }
            return json.dumps(response, ensure_ascii=False, default=str)
        except Exception:
            logger.exception(
                "get_tool_detail 查询失败,user_id:{}, conversation_id:{}",
                context["user_id"],
                context["conversation_id"],
            )
            response = {"success": False, "error": "获取工具详情失败，请稍后重试。"}
            return json.dumps(response, ensure_ascii=False)

    @tool("call_tool")
    @log
    async def call_tool(
        name: str,
        arguments: dict[str, Any],
        runtime: ToolRuntime[ToolContext],
    ):
        """
        第三级：调用已经通过 get_tool_detail 披露完整定义的业务工具。

        name 为数据库中的工具名称。
        arguments 必须严格遵循 get_tool_detail 返回的 input_schema。
        """
        context = _get_context(runtime)
        catalog: ToolCatalog = context["tool_catalog"]
        execution_session: ToolExecutionSession = context["tool_execution_session"]
        try:
            result = await tool_dispatcher.dispatch(
                tool_name=name,
                arguments=arguments,
                catalog=catalog,
                execution_session=execution_session,
                context=_build_handler_context(runtime),
            )
            response = {
                "success": result.success,
                "data": result.data,
                "error": result.error,
            }
            return _build_command(
                runtime=runtime,
                content=json.dumps(response, ensure_ascii=False, default=str),
                state_updates=result.state_updates,
            )

        except (
            ToolNotAvailableError,
            ToolNotDisclosedError,
            ToolVersionMismatchError,
            ToolPermissionDeniedError,
            ToolParameterValidationError,
        ) as error:
            # 将可安全暴露的业务校验错误返回模型，便于按规则重新披露或修正参数。
            response = {"success": False, "error": str(error)}
            return _build_command(
                runtime=runtime,
                content=json.dumps(response, ensure_ascii=False),
            )
        except Exception:
            logger.exception(
                "call_tool工具执行失败,user_id:{}, conversation_id:{}",
                context["user_id"],
                context["conversation_id"],
            )
            # 不把内部异常细节返回给模型，避免数据库错误、内部路径等信息泄露。
            response = {"success": False, "error": "工具执行失败，请稍后重试。"}
            return _build_command(
                runtime=runtime,
                content=json.dumps(response, ensure_ascii=False),
            )

    return [search_tools, get_tool_detail, call_tool]
