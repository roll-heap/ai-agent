from learning_companion.infrastructure.persistence.database.model import Conversation
from learning_companion.infrastructure.persistence.repository import ConversationRepository


async def create_conversation(session_factory, user_id:str, title:str) -> Conversation:
    async with session_factory() as session:
        async with session.begin():
            repository = ConversationRepository(session)
            conversation = await repository.create(user_id=user_id, title=title)
            return conversation

async def get_conversation(session_factory, conversation_id: str, user_id: str) -> Conversation:
    async with session_factory() as session:
        async with session.begin():
            repository = ConversationRepository(session)
            conversation = await repository.select_by_id_and_user_id(conversation_id=conversation_id, user_id=user_id)
            return conversation

async def list_conversation(session_factory, user_id:str) -> list[Conversation]:
    async with session_factory() as session:
        async with session.begin():
            repository = ConversationRepository(session)
            conversations = await repository.list_by_user_id(user_id=user_id)
            return conversations

async def update_title(session_factory, conversation: Conversation, title:str) -> list[Conversation]:
    async with session_factory() as session:
        async with session.begin():
            repository = ConversationRepository(session)
            await repository.update_title(conversation=conversation,title=title)

async def archive_conversation(session_factory, conversation: Conversation) -> list[Conversation]:
    async with session_factory() as session:
        async with session.begin():
            repository = ConversationRepository(session)
            conversation = await repository.select_by_id_and_user_id(conversation_id=conversation.id,title=conversation.title)
            await repository.update_status(conversation=conversation, status="archive")