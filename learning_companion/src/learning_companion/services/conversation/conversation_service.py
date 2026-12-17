from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from learning_companion.infrastructure.persistence.database.model import Conversation
from learning_companion.infrastructure.persistence.repository import ConversationRepository


class ConversationService:
    """Conversation业务服务"""

    def __init__(self, session: AsyncSession):
        self.repository = ConversationRepository(session=session)

    async def create_conversation(
        self,
        user_id: str,
        title: str | None = None,
    ) -> Conversation:
        """创建会话"""
        return await self.repository.create(user_id=user_id, title=title)

    async def get_conversation(
        self,
        conversation_id: UUID,
        user_id: str,
    ) -> Conversation | None:
        """查询指定用户的会话"""
        return await self.repository.select_by_id_and_user_id(
            conversation_id=conversation_id,
            user_id=user_id,
        )

    async def list_conversations(self, user_id: str) -> list[Conversation]:
        """查询用户的会话列表"""
        return await self.repository.list_by_user_id(user_id=user_id)

    async def update_title(
        self,
        conversation_id: UUID,
        user_id: str,
        title: str | None,
    ) -> Conversation | None:
        """更新会话标题"""
        conversation = await self.repository.select_by_id_and_user_id(
            conversation_id=conversation_id,
            user_id=user_id,
        )
        if conversation is None:
            return None
        return await self.repository.update_title(
            conversation=conversation,
            title=title,
        )

    async def archive_conversation(
        self,
        conversation_id: UUID,
        user_id: str,
    ) -> Conversation | None:
        """归档会话"""
        conversation = await self.repository.select_by_id_and_user_id(
            conversation_id=conversation_id,
            user_id=user_id,
        )
        if conversation is None:
            return None
        return await self.repository.update_status(
            conversation=conversation,
            status="archived",
        )
