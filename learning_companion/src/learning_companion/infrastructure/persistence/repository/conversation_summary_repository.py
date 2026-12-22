from uuid import UUID

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from learning_companion.infrastructure.persistence.database.model import Conversation, ConversationSummary, \
    ConversationSummaryVersion


class ConversationSummaryRepository:
    """会话摘要数据访问层"""
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_summary(self, conversation_id:UUID) -> ConversationSummary | None:
        statement = select(ConversationSummary).where(ConversationSummary.conversation_id==conversation_id)
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def get_current_version(self, summary:ConversationSummary) -> ConversationSummaryVersion | None:
        statement = select(ConversationSummaryVersion).where(
            ConversationSummaryVersion.id == summary.current_version_id,
            ConversationSummaryVersion.summary_id==summary.id,
            ConversationSummaryVersion.version == summary.current_version
        )
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def create_summary(self, summary_id:UUID, conversation_id: UUID, version_id:UUID) -> ConversationSummary:
        summary = ConversationSummary(id = summary_id, conversation_id=conversation_id, current_version=1, current_version_id=version_id)
        self.session.add(summary)
        await self.session.flush()
        return summary

    async def create_version(self, version: ConversationSummaryVersion) -> ConversationSummaryVersion:
        self.session.add(version)
        await self.session.flush()
        return version

    async def advance_current_version(self, summary: ConversationSummary, version: int, version_id: UUID) -> None:
        summary.current_version=version
        summary.current_version_id=version_id
        summary.updated_at=func.now()
        await self.session.flush()

    async def lock_summary(self, conversation_id: UUID,) -> ConversationSummary | None:
        statement = (select(ConversationSummary).where(ConversationSummary.conversation_id == conversation_id)
                     .with_for_update()
                     # 锁定这一行，并且强制用数据库最新数据刷新当前 Session 里已经存在的 UserMemory 对象。
                     .execution_options(populate_existing=True))
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()
