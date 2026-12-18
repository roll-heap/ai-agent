from datetime import date
from typing import List

from sqlalchemy.ext.asyncio import AsyncSession

from learning_companion.infrastructure.persistence.database.model import LearningGoal
from learning_companion.infrastructure.persistence.repository import LearningGoalRepository


class LearningService:
    """学习管理领域服务"""
    def __init__(self, session: AsyncSession):
        self.session = session
        self.repository = LearningGoalRepository(session)

    async def create_learning_goal(self, user_id:str, title:str, description:str|None=None, target_date:date|None=None) -> LearningGoal:
        """
        创建学习目标
        :user_id user_id 必须由调用方从可信上下文传入，不能由工具参数提供
        """
        normalized_title = title.strip()
        if not normalized_title:
            raise ValueError("学习目标名称不能为空")
        if len(normalized_title) > 200:
            raise ValueError("学习目标名称不能超过200个字符")
        normalized_description = description.strip() if description and description.strip() else None
        return await self.repository.create(
            user_id=user_id,
            title=normalized_title,
            description=normalized_description,
            target_date=target_date
        )

    async def query_list_by_user_id(self, user_id:str) -> List[LearningGoal]:
        return await self.repository.query_list_by_user_id(user_id=user_id)