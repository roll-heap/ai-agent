from decimal import Decimal

from learning_companion.infrastructure.logging_decorator import log
from learning_companion.services.memory.user_memory_service import UserMemoryService
from learning_companion.tools.execution import (
    HandlerContext,
    HandlerResult,
    BaseToolHandler,
)


class CreateUserMemoryHandler(BaseToolHandler):
    handler_key = "create_user_memory"

    @log
    async def execute(self, *, arguments: dict, context: HandlerContext):
        service = UserMemoryService(session=context.session)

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

        return HandlerResult.ok({
            "id": str(memory.id),
            "memory_type": memory.memory_type,
            "memory_key": memory.memory_key,
            "memory_content": version.memory_content,
            "version": version.version,
            "importance": memory.importance,
            "expires_at": memory.expires_at.isoformat() if memory.expires_at else None,
        })


class GetUserMemoryHandler(BaseToolHandler):
    handler_key = "get_user_memory"

    @log
    async def execute(self, *, arguments: dict, context: HandlerContext):
        service = UserMemoryService(session=context.session)
        result = await service.get_memory_by_business_key(
            user_id=context.user_id,
            memory_type=arguments["memory_type"],
            memory_key=arguments["memory_key"],
        )
        if result is None:
            return HandlerResult.ok({"found": False,})

        memory, version = result

        return HandlerResult.ok({
            "found": True,
            "data": {
                "id": str(memory.id),
                "memory_type": memory.memory_type,
                "memory_key": memory.memory_key,
                "memory_content": version.memory_content,
                "version": version.version,
                "importance": memory.importance,
                "expires_at": memory.expires_at.isoformat() if memory.expires_at else None,
            }
        })

# class UpdateUserMemoryHandler(BaseToolHandler):