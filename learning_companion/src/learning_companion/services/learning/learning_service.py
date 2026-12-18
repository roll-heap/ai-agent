from datetime import date
from typing import List, Literal
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from learning_companion.infrastructure.persistence.database.model import LearningGoal
from learning_companion.infrastructure.persistence.repository import LearningGoalRepository

LearningGoalStatus = Literal["active", "completed", "paused"]

class LearningService:
    """学习管理领域服务"""

    VALID_STATUSES = {"active", "completed", "paused"}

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

    async def update_learning_goal(
            self,
            goal_id: UUID,
            user_id: str,
            title:str|None = None,
            description:str|None=None,
            target_date: date | None = None,
            status: LearningGoalStatus | None = None,
    ) -> LearningGoal | None:
        fields = {}
        if title is not None:
            normalized_title = title.strip()
            if not normalized_title:
                raise ValueError("学习目标名称不能为空")
            if len(normalized_title) > 200:
                raise ValueError("学习目标名称不能超过200个字符")
            fields["title"] = normalized_title
        if description is not None:
            normalized_description = description.strip()
            fields["description"] = normalized_description or None
        if target_date is not None:
            fields["target_date"] = target_date
        if status is not None:
            if status not in self.VALID_STATUSES:
                raise ValueError("学习目标状态只能是 active、completed 或 paused")
            fields["status"] = status
        if not fields:
            raise ValueError("请至少提供一个需要修改的字段")
        goal = await self.repository.update(goal_id=goal_id, user_id=user_id, **fields)
        if goal is None:
            raise ValueError("未找到该学习目标")
        return goal