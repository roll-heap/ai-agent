from datetime import date
from uuid import UUID

from learning_companion.infrastructure.logging_decorator import log
from learning_companion.services.learning.learning_service import LearningService
from learning_companion.tools.execution import (
    HandlerContext,
    HandlerResult,
    BaseToolHandler,
)


class CreateLearningGoalHandler(BaseToolHandler):
    handler_key = "create_learning_goal"

    @log
    async def execute(self, *, arguments: dict, context: HandlerContext):
        service = LearningService(session=context.session)
        goal = await service.create_learning_goal(
            user_id=context.user_id,
            title=arguments["title"],
            description=arguments.get("description"),
            target_date=date.fromisoformat(arguments["target_date"]) if arguments.get("target_date") else None
        )

        return HandlerResult.ok({
            "id": str(goal.id),
            "title": goal.title,
            "description": goal.description,
            "target_date": goal.target_date.isoformat() if goal.target_date else None,
            "status": goal.status,
        })



class ListLearningGoalsHandler(BaseToolHandler):
    handler_key = "list_learning_goals"

    @log
    async def execute(self, *, arguments: dict, context: HandlerContext):
        service = LearningService(session=context.session)
        goals = await service.query_list_by_user_id(user_id=context.user_id)
        return HandlerResult.ok([
            {
                "id": str(goal.id),
                "title": goal.title,
                "description": goal.description,
                "target_date": goal.target_date.isoformat() if goal.target_date else None,
                "status": goal.status,
            } for goal in goals
        ])


class UpdateLearningGoalHandler(BaseToolHandler):
    handler_key = "update_learning_goal"

    @log
    async def execute(self, *, arguments: dict, context: HandlerContext):
        service = LearningService(session=context.session)
        goal = await service.update_learning_goal(
            goal_id=UUID(arguments["goal_id"]),
            user_id=context.user_id,
            title=arguments.get("title"),
            description=arguments.get("description"),
            target_date=date.fromisoformat(arguments["target_date"]) if arguments.get("target_date") else None,
            status=arguments.get("status"),
        )
        if goal is None:
            return HandlerResult.fail("未找到对应的学习目标")
        return HandlerResult.ok({
            "id": str(goal.id),
            "title": goal.title,
            "description": goal.description,
            "target_date": goal.target_date.isoformat() if goal.target_date else None,
            "status": goal.status,
        })