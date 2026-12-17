from datetime import date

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