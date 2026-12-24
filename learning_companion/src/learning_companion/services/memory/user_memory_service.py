from datetime import datetime, timezone
from decimal import Decimal
from enum import Enum
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from learning_companion.infrastructure.logging_decorator import log
from learning_companion.infrastructure.persistence.database.model import UserMemory, UserMemoryVersion, OutboxEvent
from learning_companion.infrastructure.persistence.repository import UserMemoryRepository, OutboxEventRepository

_UNSET = object()

class SourceTypeEnum(Enum):
    # 用户明确指定/提供的
    EXPLICIT = "explicit"
    # 推理得出
    INFERRED = "inferred"
    # 系统记忆
    SYSTEM = "system"

    @staticmethod
    def list() -> list[str]:
        return [item.value for item in SourceTypeEnum]


class UserMemoryService:

    def __init__(self, session:AsyncSession):
        self.session = session
        self.user_memory_repository = UserMemoryRepository(session)
        self.outbox_event_repository = OutboxEventRepository(session)

    @staticmethod
    def _validate_content(memory_content: dict) -> None:
        if not isinstance(memory_content, dict) or not memory_content:
            raise ValueError("记忆正文必须是非空Json对象")

    @staticmethod
    def _validate_source(source_type:str, confidence:Decimal, evidence:list, source_conversation_id:UUID|None, source_message_id:str|None) -> None:
        if source_type not in SourceTypeEnum.list():
            raise ValueError("不支持的记忆来源")
        # 记忆证据置信度，取值范围为零至一
        if not Decimal("0") <= confidence <= Decimal("1"):
            raise ValueError("confidence必须在0到1之间")
        # 推断型记忆必须经过独立的记忆策略审核。
        # 当前尚未实现审核机制，因此暂不允许直接写入。
        if source_type == SourceTypeEnum.INFERRED.value:
            raise ValueError("推断型记忆尚未经过记忆策略审核")
        if source_type == SourceTypeEnum.EXPLICIT.value:
            if not source_conversation_id and not source_message_id and not evidence:
                raise ValueError("明确表达的记忆必须提供来源证据")
        if source_type == SourceTypeEnum.SYSTEM.value and not evidence:
            raise ValueError("系统生成的记忆必须提供业务来源证据")

    @staticmethod
    def _validate_business_key(memory_type:str, memory_key:str) -> None:
        if not memory_type or not memory_type.strip() or len(memory_type) > 32:
            raise ValueError("memory_type 不能为空并且长度不能超过 32")
        if not memory_key or not memory_key.strip() or len(memory_key) > 128:
            raise ValueError("memory_key 不能为空并且长度不能超过 128")

    async def _create_upsert_event(self, memory:UserMemory, version: UserMemoryVersion) -> OutboxEvent:
        """为记忆版本创建向量索引事件"""
        event = OutboxEvent(
            idempotency_key=f"memory:{memory.id}:upsert:v{version.version}",
            event_type="memory.index.upsert",
            aggregate_type="memory",
            aggregate_id=memory.id,
            aggregate_version=version.version,
            event_payload={
                "memory_id": str(memory.id),
                "version_id": str(version.id),
                "version": version.version,
            }
        )
        return await self.outbox_event_repository.create(event)

    @log
    async def create_memory(
            self,
            user_id: str,
            memory_type: str,
            memory_key: str,
            memory_content: dict,
            source_type: str,
            confidence: Decimal,
            evidence: list,
            source_conversation_id: UUID | None = None,
            source_message_id: str | None = None,
            importance: int = 3,
            expires_at: datetime | None = None,
    ) -> tuple[UserMemory, UserMemoryVersion]:
        """创建一条新记忆及其第一个版本"""
        self._validate_business_key(memory_type, memory_key)
        self._validate_content(memory_content)
        self._validate_source(source_type, confidence, evidence, source_conversation_id, source_message_id,)
        if not 1 <= importance <= 5:
            raise ValueError("importance 必须在 1 到 5 之间")
        # 检查业务键是否已经存在
        existing = await self.user_memory_repository.lock_by_business_key(user_id, memory_type, memory_key)
        if existing is not None:
            raise ValueError("该业务键对应的记忆已经存在")
        memory_id = uuid4()
        version_id = uuid4()
        memory = UserMemory(
            id=memory_id,
            user_id=user_id,
            memory_type=memory_type,
            memory_key=memory_key,
            current_version=1,
            current_version_id=version_id,
            status="active",
            importance=importance,
            expires_at=expires_at,
        )
        await self.user_memory_repository.create_memory(memory)
        version = UserMemoryVersion(
            id=version_id,
            memory_id=memory_id,
            version=1,
            memory_content=memory_content,
            source_type=source_type,
            source_conversation_id=source_conversation_id,
            source_message_id=source_message_id,
            confidence=confidence,
            evidence=evidence,
            change_reason="created",
        )
        await self.user_memory_repository.create_version(version)
        await self._create_upsert_event(memory, version)
        return memory, version

    async def get_memory(self, memory_id:UUID, user_id:str) -> UserMemory|None:
        """根据记忆ID和用户ID查询记忆"""
        return await self.user_memory_repository.get_by_id_and_user_id(memory_id, user_id)

    async def list_user_memory(self, user_id: str) -> list[UserMemoryVersion]:
        """查询当前用户所有有效记忆的当前版本"""
        return await self.user_memory_repository.list_user_memory(user_id)

    async def get_current_version(self, memory_id: UUID, user_id: str) -> UserMemoryVersion | None:
        """查询记忆当前版本"""
        memory = await self.user_memory_repository.get_by_id_and_user_id(memory_id, user_id)
        if memory is None:
            return None
        return await self.user_memory_repository.get_current_version(memory)

    async def list_versions(self, memory_id: UUID, user_id: str) -> list[UserMemoryVersion] | None:
        """查询记忆历史版本"""
        memory = await self.user_memory_repository.get_by_id_and_user_id(memory_id, user_id)
        if memory is None:
            return None
        return await self.user_memory_repository.list_versions(user_id, memory_id)

    @log
    async def update_memory(
            self,
            memory_id: UUID,
            user_id: str,
            memory_content: dict,
            source_type: str,
            confidence: Decimal,
            evidence: list,
            source_conversation_id: UUID | None = None,
            source_message_id: str | None = None,
            importance: int | None = None,
            expires_at: datetime | None | object = _UNSET,
    ) -> tuple[UserMemory, UserMemoryVersion]:
        """更新记忆：创建新版本，不覆盖历史内容"""
        self._validate_content(memory_content)
        self._validate_source(source_type, confidence, evidence, source_conversation_id, source_message_id,)
        if importance is not None and not 1 <= importance <= 5:
            raise ValueError("importance 必须在 1 到 5 之间")
        memory = await self.user_memory_repository.lock_by_id_and_user_id(memory_id, user_id,)
        if memory is None:
            raise ValueError("记忆不存在或不属于当前用户")
        if memory.status != "active":
            raise ValueError("只有 active 状态的记忆允许更新")
        current_version = await self.user_memory_repository.get_current_version(memory)
        if current_version is None:
            raise RuntimeError("记忆当前版本指针无效")

        next_version = memory.current_version + 1
        version_id = uuid4()
        version = UserMemoryVersion(
            id=version_id,
            memory_id=memory.id,
            version=next_version,
            memory_content=memory_content,
            source_type=source_type,
            source_conversation_id=source_conversation_id,
            source_message_id=source_message_id,
            confidence=confidence,
            evidence=evidence,
            change_reason="updated",
        )
        await self.user_memory_repository.create_version(version)
        if importance is not None:
            memory.importance = importance
        # 默认值是 _UNSET，如果不传值就是 _UNSET
        if expires_at is not _UNSET:
            memory.expires_at = expires_at

        updated_memory = await self.user_memory_repository.advance_current_version(
            memory,
            expected_version=current_version.version,
            expected_version_id=current_version.id,
            new_version=next_version,
            new_version_id=version_id,
        )
        if updated_memory is None:
            raise RuntimeError("记忆版本更新发生并发冲突")
        await self._create_upsert_event(updated_memory, version)
        return updated_memory, version

    @log
    async def restore_version(self, memory_id: UUID, user_id: str, target_version: int) -> tuple[UserMemory, UserMemoryVersion]:
        """恢复历史内容：复制历史内容创建一个新版本"""
        memory = await self.user_memory_repository.lock_by_id_and_user_id(memory_id, user_id,)
        if memory is None:
            raise ValueError("记忆不存在或不属于当前用户")
        if memory.status != "active":
            raise ValueError("只有 active 状态的记忆允许恢复版本")
        current_version = await self.user_memory_repository.get_current_version(memory)
        if current_version is None:
            raise RuntimeError("记忆当前版本指针无效")
        target = await self.user_memory_repository.get_version_by_number(user_id, memory_id, target_version)
        if target is None:
            raise ValueError("指定的历史版本不存在")
        next_version = memory.current_version + 1
        version_id = uuid4()
        version = UserMemoryVersion(
            id=version_id,
            memory_id=memory.id,
            version=next_version,
            memory_content=target.memory_content,
            source_type=target.source_type,
            source_conversation_id=target.source_conversation_id,
            source_message_id=target.source_message_id,
            confidence=target.confidence,
            evidence=[
                *target.evidence,
                {
                    "type": "restore",
                    "restored_from_version_id": str(target.id),
                    "restored_from_version": target.version,
                },
            ],
            change_reason="restore",
        )
        await self.user_memory_repository.create_version(version)
        updated_memory = await self.user_memory_repository.advance_current_version(
            memory,
            expected_version=current_version.version,
            expected_version_id=current_version.id,
            new_version=next_version,
            new_version_id=version_id,
        )
        if updated_memory is None:
            raise RuntimeError("恢复记忆版本发生并发冲突")
        await self._create_upsert_event(updated_memory, version)
        return updated_memory, version

    @log
    async def archive_memory(self, memory_id: UUID, user_id: str,) -> UserMemory:
        """归档记忆，保留历史数据"""
        memory = await self.user_memory_repository.lock_by_id_and_user_id(memory_id, user_id)
        if memory is None:
            raise ValueError("记忆不存在或不属于当前用户")
        if memory.status == "deleting":
            raise ValueError("记忆正在删除，不能归档")
        if memory.status == "archived":
            return memory
        updated_memory = await self.user_memory_repository.update_status(
            memory,
            expected_version=memory.current_version,
            expected_version_id=memory.current_version_id,
            status="archived",
        )
        if updated_memory is None:
            raise RuntimeError("归档记忆发生并发冲突")
        return updated_memory

    @log
    async def delete_memory(self, memory_id: UUID, user_id: str,) -> UserMemory:
        """逻辑删除记忆，并写入 Qdrant 清理事件"""
        memory = await self.user_memory_repository.lock_by_id_and_user_id(memory_id, user_id,)
        if memory is None:
            raise ValueError("记忆不存在或不属于当前用户")
        # 删除请求幂等：已经进入 deleting 状态时不重复创建事件
        if memory.status == "deleting":
            return memory
        current_version = await self.user_memory_repository.get_current_version(memory)
        if current_version is None:
            raise RuntimeError("记忆当前版本指针无效")
        updated_memory = await self.user_memory_repository.update_status(
            memory,
            expected_version=current_version.version,
            expected_version_id=current_version.id,
            status="deleting",
        )
        if updated_memory is None:
            raise RuntimeError("删除记忆发生并发冲突")
        # 删除事件版本号必须大于此前的记忆版本号
        delete_version = current_version.version + 1
        event = OutboxEvent(
            idempotency_key=f"memory:{memory.id}:delete:v{delete_version}",
            event_type="memory.index.delete",
            aggregate_type="memory",
            aggregate_id=memory.id,
            aggregate_version=delete_version,
            event_payload={
                "memory_id": str(memory.id),
                "current_version": current_version.version,
            },
        )
        await self.outbox_event_repository.create(event)
        return updated_memory

    async def get_memory_by_business_key(self, user_id:str, memory_type:str, memory_key:str) -> tuple[UserMemory, UserMemoryVersion]|None:
        """根据业务键查询当前有效的用户记忆及其当前版本"""
        self._validate_business_key(memory_type, memory_key)
        memory = await self.user_memory_repository.get_by_business_key(user_id, memory_type, memory_key)
        if memory is None or memory.status != "active":
            return None
        now = datetime.now(timezone.utc)
        if memory.expires_at is not None and memory.expires_at <= now:
            return None
        version = await self.user_memory_repository.get_current_version(memory)
        if version is None:
            raise RuntimeError("记忆当前版本指针无效")
        return memory, version

