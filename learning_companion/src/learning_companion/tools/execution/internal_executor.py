import asyncio
from typing import Mapping

from loguru import logger

from learning_companion.infrastructure.logging_decorator import log
from learning_companion.infrastructure.persistence.database.model import Tool
from learning_companion.tools.execution.context import HandlerContext
from learning_companion.tools.execution.contracts import ToolExecutionResult, HandlerResult
from learning_companion.tools.execution.exceptions import ToolNotAvailableError, ToolHandlerNotFoundError, \
    ToolExecutionTimeoutError
from learning_companion.tools.execution.handler_registry import HandlerRegistry
from learning_companion.tools.execution.schema_validator import ToolSchemaValidator


class InternalToolExecutor:

    def __init__(self, registry:HandlerRegistry, schema_validator: ToolSchemaValidator):
        self.registry = registry
        self.schema_validator = schema_validator

    async def execute(self, *, tool:Tool, arguments:dict, context:HandlerContext) -> ToolExecutionResult:
        if tool.status != "active":
            raise ToolNotAvailableError("工具当前不可用")
        if tool.executor_type != "internal":
            raise ToolNotAvailableError("当前工具不支持内部执行")
        executor_config = tool.executor_config
        if not isinstance(executor_config, Mapping):
            raise ToolNotAvailableError("工具执行配置无效")
        handler_key = executor_config.get("handler_key")
        if not isinstance(handler_key, str) or not handler_key:
            raise ToolNotAvailableError("工具缺少 handler_key")

        handler = self.registry.get(handler_key)
        if handler is None:
            raise ToolHandlerNotFoundError(f"未注册对应 Handler：{handler_key}")
        validated_arguments = self.schema_validator.validate(
            tool.input_schema,
            arguments,
        )
        try:
            logger.info("工具开始执行，tool_id={}，tool_name={}，handler_key={}", tool.id, tool.name, handler_key)
            async with asyncio.timeout(tool.timeout_seconds):
                result = await handler.execute(arguments=validated_arguments, context=context)

            logger.info("工具执行完成，tool_id={}，tool_name={}，handler_key={}，success={}", tool.id, tool.name, handler_key, result.success)
        except ToolExecutionTimeoutError as exc:
            logger.exception("工具执行超时，tool_id={}，tool_name={}，handler_key={}", tool.id, tool.name, handler_key)
            return ToolExecutionResult.fail(
                tool_id=tool.id,
                tool_name=tool.name,
                tool_version=tool.version,
                error="工具执行超时，请稍后再试。"
            )
        except Exception as exc:
            logger.exception("工具执行异常，tool_id={}，tool_name={}，handler_key={}", tool.id, tool.name, handler_key)
            return ToolExecutionResult.fail(
                tool_id=tool.id,
                tool_name=tool.name,
                tool_version=tool.version,
                error=str(exc)
            )

        if not isinstance(result, HandlerResult):
            raise TypeError(f"Handler 必须返回 HandlerResult：{handler_key}")

        if result.success:
            return ToolExecutionResult.ok(
                tool_id=tool.id,
                tool_name=tool.name,
                tool_version=tool.version,
                data=result.data,
                state_updates=result.state_updates,
            )
        else:
            return ToolExecutionResult.fail(
                tool_id=tool.id,
                tool_name=tool.name,
                tool_version=tool.version,
                error=result.error
            )
