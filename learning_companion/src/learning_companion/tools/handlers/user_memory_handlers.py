from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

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

class ListUserMemoryHandler(BaseToolHandler):
    """查询用户可用的记忆列表"""

    handler_key = "list_user_memories"

    async def execute(self, *, arguments: dict[str, Any], context: HandlerContext) -> HandlerResult:
        service = UserMemoryService(session=context.session)
        versions = await service.list_user_memory(user_id=context.user_id)
        return HandlerResult.ok([
            {
                "version": item.version,
                "memory_content": item.memory_content,
                "source_type": item.source_type,
                "confidence": item.confidence,
                "change_reason": item.change_reason,
                "created_at": item.created_at.isoformat()
            } for item in versions
        ])


class UpdateUserMemoryHandler(BaseToolHandler):

    handler_key="update_user_memory"

    @log
    async def execute(self, *, arguments: dict[str, Any], context: HandlerContext) -> HandlerResult:
        service = UserMemoryService(session=context.session)
        kwargs = {
            "memory_id": UUID(arguments["memory_id"]),
            "user_id": context.user_id,
            "memory_content": arguments["memory_content"],
            "source_type": "explicit",
            "confidence": Decimal("1.0"),
            "evidence": [],
            "source_conversation_id": context.conversation_id,
        }
        if "importance" in arguments:
            kwargs["importance"] = arguments["importance"]
        if "expires_at" in arguments:
            value = arguments["expires_at"]
            kwargs["expires_at"] = datetime.fromisoformat(value) if value is not None else None

        memory, version = await service.update_memory(**kwargs)
        return HandlerResult.ok({
            "memory_id": str(memory.id),
            "version": version.version,
            "memory_content": version.memory_content,
            "importance": memory.importance,
            "expires_at": memory.expires_at.isoformat() if memory.expires_at else None
        })


class ListUserMemoryVersionHandler(BaseToolHandler):

    handler_key="list_user_memory_versions"

    @log
    async def execute(self, *, arguments: dict[str, Any], context: HandlerContext) -> HandlerResult:
        service = UserMemoryService(session=context.session)
        versions = await service.list_versions(memory_id=UUID(arguments["memory_id"]), user_id=context.user_id)
        if versions is None:
            return HandlerResult.fail("记忆不存在或不属于当前用户")
        return HandlerResult.ok([
            {
                "version":item.version,
                "memory_content":item.memory_content,
                "source_type":item.source_type,
                "confidence":item.confidence,
                "change_reason":item.change_reason,
                "created_at": item.created_at.isoformat()
            } for item in versions
        ])

class RestoreUserMemoryVersionHandler(BaseToolHandler):

    handler_key="restore_user_memory_version"

    @log
    async def execute(self, *, arguments: dict[str, Any], context: HandlerContext) -> HandlerResult:
        service = UserMemoryService(session=context.session)
        memory, version = await service.restore_version(
            memory_id=UUID(arguments["memory_id"]),
            user_id=context.user_id,
            target_version=arguments["target_version"],
        )
        return HandlerResult.ok({
            "memory_id": str(memory.id),
            "target_version": arguments["target_version"],
            "restored_version": version.version,
            "memory_content": version.memory_content,
        })

class ArchiveUserMemoryHandler(BaseToolHandler):
    handler_key = "archive_user_memory"

    @log
    async def execute(self, *, arguments: dict, context: HandlerContext):
        service = UserMemoryService(session=context.session)
        memory = await service.archive_memory(memory_id=UUID(arguments["memory_id"]), user_id=context.user_id)
        return HandlerResult.ok({
            "memory_id": str(memory.id),
            "status": memory.status,
        })


class DeleteUserMemoryHandler(BaseToolHandler):
    handler_key = "delete_user_memory"

    @log
    async def execute(self, *, arguments: dict, context: HandlerContext):
        service = UserMemoryService(session=context.session)
        memory = await service.delete_memory(memory_id=UUID(arguments["memory_id"]), user_id=context.user_id)
        return HandlerResult.ok({
            "memory_id": str(memory.id),
            "status": memory.status
        })