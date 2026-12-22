from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from learning_companion.infrastructure.persistence.database.model import OutboxEvent


class OutboxEventRepository:
    """
    Transactional Outbox 事件数据访问层
    """
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_idempotency_key(self, idempotency_key:str) -> OutboxEvent|None:
        """
        根据幂等键查询 Outbox 事件
        :param idempotency_key:
        :return:
        """
        statement = select(OutboxEvent).where(OutboxEvent.idempotency_key==idempotency_key)
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()

    async def create(self, event:OutboxEvent) -> OutboxEvent:
        """
        创建 Outbox 事件

        只执行 flush，不提交事务。
        """
        self.session.add(event)
        await self.session.flush()
        return event