from datetime import date
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from learning_companion.infrastructure.persistence.database.model import LearningGoal


class LearningGoalRepository:
    """learningGoal 数据访问层"""
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(self, user_id:str, title:str, description: str|None=None, target_date:date|None=None):
        """创建学习目标"""
        goal = LearningGoal(
            user_id=user_id,
            title=title,
            description=description,
            target_date=target_date
        )
        self.session.add(goal)
        # 发送insert，但不提交事物
        await self.session.flush()
        # 确保数据库生成的字段已加载
        await self.session.refresh(goal)
        return goal

    async def query_list_by_user_id(self, user_id:str) -> list[LearningGoal]:
        statement = (select(LearningGoal)
                     .where(LearningGoal.user_id == user_id)
                     .order_by(LearningGoal.created_at.desc()))
        result = await self.session.execute(statement=statement)
        return list(result.scalars().all())

    async def get_by_id_and_user_id(self, goal_id:UUID, user_id:str) -> LearningGoal|None:
        statement = select(LearningGoal).where(LearningGoal.id==goal_id,LearningGoal.user_id==user_id)
        result = await self.session.execute(statement)
        return result.scalar_one_or_none()


    async def update(self, goal_id:UUID, user_id:str, **fields) -> LearningGoal | None:
        """更新置顶用户的学习目标"""
        statement = select(LearningGoal).where(LearningGoal.id == goal_id, LearningGoal.user_id==user_id)
        result  = await self.session.execute(statement)
        goal = result.scalar_one_or_none()
        if goal is None:
            return None
        for field, value in fields.items():
            setattr(goal, field, value)
        await self.session.flush()
        await self.session.refresh(goal)
        return goal