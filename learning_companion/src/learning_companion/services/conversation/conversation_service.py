from uuid import UUID

from learning_companion.infrastructure.persistence.database.model import Conversation
from learning_companion.infrastructure.persistence.repository import ConversationRepository

class ConversationService:

    def __init__(self, session):
        self.session = session
        self.repository = ConversationRepository(session=session)

    async def create_conversation(self, user_id:str, title:str|None = None) -> Conversation:
        """创建会话"""
        async with self.session.begin():
            conversation = await self.repository.create(user_id=user_id, title=title)
            return conversation

    async def get_conversation(self, conversation_id: UUID, user_id: str) -> Conversation:
        async with self.session.begin():
            conversation = await self.repository.select_by_id_and_user_id(conversation_id=conversation_id, user_id=user_id)
            return conversation

    async def list_conversation(self, user_id:str) -> list[Conversation]:
            async with self.session.begin():
                conversations = await self.repository.list_by_user_id(user_id=user_id)
                return conversations

    async def update_title(self, conversation_id:UUID, user_id: str, title:str) -> Conversation|None:
        async with self.session.begin():
            conversation = await self.repository.select_by_id_and_user_id(conversation_id=conversation_id,user_id=user_id)
            if conversation is None:
                return None
            return await self.repository.update_title(conversation=conversation,title=title)

    async def archive_conversation(self, conversation_id:UUID, user_id: str) -> Conversation|None:
        async with self.session.begin():
            conversation = await self.repository.select_by_id_and_user_id(conversation_id=conversation_id,user_id=user_id)
            if conversation is None:
                return None
            return await self.repository.update_status(conversation=conversation, status="archived")