from decimal import Decimal

from learning_companion.services.memory.user_memory_service import UserMemoryService
from learning_companion.tools.execution import (
    HandlerContext,
    HandlerResult,
    ToolHandler,
)


class CreateUserMemoryHandler(ToolHandler):
    handler_key = "create_user_memory"

    async def execute(self, *, arguments: dict, context: HandlerContext):
        service = UserMemoryService(session=context.session)

        try:
            memory, version = await service.create_memory(
                user_id=context.user_id,
                memory_type=arguments["memory_type"],
                memory_key=arguments["memory_key"],
                memory_content=arguments["memory_content"],
                source_type="explicit",
                confidence=Decimal("1.0"),
                evidence=[],
                source_conversation_id=context.conversation_id,
                importance=arguments.get("importance", 3),
            )

            return HandlerResult.success({
                "id": str(memory.id),
                "memory_type": memory.memory_type,
                "memory_key": memory.memory_key,
                "memory_content": version.memory_content,
                "version": version.version,
                "importance": memory.importance,
                "expires_at": (
                    memory.expires_at.isoformat()
                    if memory.expires_at else None
                ),
            })

        except Exception:
            # 详细异常由统一日志设施记录，不向模型泄露内部异常信息。
            return HandlerResult.fail(
                "创建用户记忆时发生异常"
            )


class GetUserMemoryHandler(ToolHandler):
    handler_key = "get_user_memory"

    async def execute(self, *, arguments: dict, context: HandlerContext):
        service = UserMemoryService(session=context.session)

        try:
            result = await service.get_memory_by_business_key(
                user_id=context.user_id,
                memory_type=arguments["memory_type"],
                memory_key=arguments["memory_key"],
            )

            if result is None:
                return HandlerResult.success({
                    "found": False,
                })

            memory, version = result

            return HandlerResult.success({
                "found": True,
                "data": {
                    "id": str(memory.id),
                    "memory_type": memory.memory_type,
                    "memory_key": memory.memory_key,
                    "memory_content": version.memory_content,
                    "version": version.version,
                    "importance": memory.importance,
                    "expires_at": (
                        memory.expires_at.isoformat()
                        if memory.expires_at else None
                    ),
                },
            })

        except Exception:
            return HandlerResult.fail(
                "查询用户记忆时发生异常"
            )