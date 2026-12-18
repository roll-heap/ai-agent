from datetime import date
from typing import List, Literal, Mapping, Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from learning_companion.infrastructure.persistence.database.model import LearningGoal
from learning_companion.infrastructure.persistence.repository import LearningGoalRepository, LearningPlanRepository

LearningGoalStatus = Literal["active", "completed", "paused"]

class LearningService:
    """学习管理领域服务"""

    VALID_STATUSES = {"active", "completed", "paused"}
    MAX_PLAN_STAGES = 20

    def __init__(self, session: AsyncSession):
        self.session = session
        self.goal_repository = LearningGoalRepository(session=session)
        self.plan_repository = LearningPlanRepository(session=session)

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
        return await self.goal_repository.create(
            user_id=user_id,
            title=normalized_title,
            description=normalized_description,
            target_date=target_date
        )

    async def query_list_by_user_id(self, user_id:str) -> List[LearningGoal]:
        return await self.goal_repository.query_list_by_user_id(user_id=user_id)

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
        goal = await self.goal_repository.update(goal_id=goal_id, user_id=user_id, **fields)
        if goal is None:
            raise ValueError("未找到该学习目标")
        return goal


    async def _validate_learning_plan(self, goal_id: UUID, user_id:str, title:str, description: str|None, stages: list[Mapping[str, Any]]) -> tuple[LearningGoal, str, str|None, list[dict]]:
        """
        校验计划及阶段数据
        :param goal_id:
        :param user_id:
        :param title:
        :param description:
        :param stage:
        :return:
        """
        goal = await self.goal_repository.get_by_id_and_user_id(goal_id, user_id)
        if goal is None:
            raise ValueError("学习目标不存在或无权访问")
        normalized_title = title.strip()
        if not normalized_title:
            raise ValueError("学习计划名不能为空")
        if len(normalized_title) > 200:
            raise ValueError("学习计划名不能超过200个字符")
        normalized_description = (
            description.strip()
            if description and description.strip()
            else None
        )
        if not stages:
            raise ValueError("学习计划至少需要一个阶段")
        if len(stages) > self.MAX_PLAN_STAGES:
            raise ValueError(
                f"学习计划最多支持 {self.MAX_PLAN_STAGES} 个阶段"
            )

        normalized_stages = []

        for index, stage in enumerate(stages, start=1):
            stage_name = str(stage["stage_name"]).strip()
            learning_content = str(stage["learning_content"]).strip()
            expected_outcome = str(stage["expected_outcome"]).strip()
            stage_order = stage["stage_order"]
            if not stage_name:
                raise ValueError(f"第 {index} 个阶段名称不能为空")
            if len(stage_name) > 200:
                raise ValueError(f"第 {index} 个阶段名称不能超过200个字符")
            if not learning_content:
                raise ValueError(f"第 {index} 个阶段学习内容不能为空")
            if not expected_outcome:
                raise ValueError(f"第 {index} 个阶段预期成果不能为空")
            if stage_order != index:
                raise ValueError("阶段顺序必须从 1 开始连续排列")
            normalized_stages.append(
                {
                    "stage_name": stage_name,
                    "learning_content": learning_content,
                    "expected_outcome": expected_outcome,
                    "stage_order": stage_order,
                }
            )
        return goal, normalized_title, normalized_description, normalized_stages


    async def prepare_learning_plan(
            self,
            goal_id:UUID,
            user_id:str,
            title:str,
            description:str|None,
            stages:list[Mapping[str, Any]]
    ) -> dict:
        """
        准备学习计划草案，只查询和校验不写入数据库
        :param goal_id:
        :param user_id:
        :param title:
        :param description:
        :param stages:
        :return:
        """
        goal, title, description, stages = (
            await self._validate_learning_plan(
                goal_id=goal_id,
                user_id=user_id,
                title=title,
                description=description,
                stages=stages,
            )
        )
        return {
            "goal_id": str(goal.id),
            "goal_title": goal.title,
            "title": title,
            "description": description,
            "stages": stages,
        }

    async def create_learning_plan(
            self,
            goal_id: UUID,
            user_id: str,
            title: str,
            description: str | None,
            stages: list[Mapping[str, Any]],
    ):
        """
        正式创建学习计划。
        写入前再次校验目标归属，避免仅依赖草案阶段的检查。
        """
        _, title, description, stages = (
            await self._validate_learning_plan(
                goal_id=goal_id,
                user_id=user_id,
                title=title,
                description=description,
                stages=stages,
            )
        )

        return await self.plan_repository.create(
            goal_id=goal_id,
            user_id=user_id,
            title=title,
            description=description,
            stages=stages,
        )