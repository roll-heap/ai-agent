from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from learning_companion.infrastructure.persistence.database.model import LearningPlan, LearningPlanStage


class LearningPlanRepository:
    """LearningPlan数据访问层"""
    def __init__(self, session:AsyncSession):
        self.session = session

    async def create(self, goal_id:UUID, user_id: str, title:str, description:str|None, stages:list[dict]) -> tuple[LearningPlan, list[LearningPlanStage]]:
        """
        创建学习计划及其阶段。
        不提交事务，事务由 FastAPI 数据库依赖统一管理。
        """
        plan = LearningPlan(
            goal_id=goal_id,
            user_id=user_id,
            title=title,
            description=description
        )
        self.session.add(plan)
        await self.session.flush()
        stage_models = [
            LearningPlanStage(
                plan_id=plan.id,
                stage_name=stage["stage_name"],
                learning_content=stage['learning_content'],
                expected_outcome=stage["expected_outcome"],
                stage_order=stage["stage_order"]
            ) for stage in stages
        ]
        self.session.add_all(stage_models)
        await self.session.flush()
        await self.session.refresh(plan)
        return plan, stage_models
