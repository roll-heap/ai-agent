from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from learning_companion.infrastructure.persistence.database.model import Conversation


class ConversationRepository:
    """Conversation数据访问层"""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(self, user_id: str, title: str | None = None) -> Conversation:
        """创建会话"""
        conversion = Conversation(user_id=user_id, title=title)
        self.session.add(conversion)
        # flush() 会将 INSERT 发送到数据库，使数据库生成的字段值可以回填到 ORM 对象，但不会提交事务。
        # HTTP 请求的事务由 FastAPI 数据库依赖统一管理。
        await self.session.flush()
        return conversion

    async def select_by_id_and_user_id(self, conversation_id: UUID, user_id: str):
        # 同时使用conversation_id和user_id查询避免用户通过猜测其他人的会话 ID 访问他人的数据。
        statement = (select(Conversation)
                     .where(Conversation.id == conversation_id, Conversation.user_id == user_id))
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def list_by_user_id(self, user_id: str) -> list[Conversation]:
        """查询用户的会话列表"""
        statement = (select(Conversation)
                     .where(Conversation.user_id == user_id)
                     .order_by(Conversation.created_at.desc()))
        result = await self.session.execute(statement)
        return list(result.scalars().all())

    async def update_title(self, conversation: Conversation, title: str | None) -> Conversation:
        """更新会话标题"""
        conversation.title = title
        await self.session.flush()
        return conversation

    async def update_status(self, conversation: Conversation, status: str) -> Conversation:
        """更新会话状态"""
        conversation.status = status
        await self.session.flush()
        return conversation

    async def lock_conversation(self, conversation_id: UUID, user_id:str) -> Conversation | None:
        statement = (select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.user_id == user_id
        ).with_for_update()
        # 锁定这一行，并且强制用数据库最新数据刷新当前 Session 里已经存在的 UserMemory 对象。
         .execution_options(populate_existing=True))
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()