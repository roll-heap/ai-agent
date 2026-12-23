from datetime import date
from typing import Any
from uuid import UUID

from learning_companion.services.learning.learning_service import LearningService
from learning_companion.tools.execution import (
    HandlerContext,
    HandlerResult,
    ToolHandler,
)


class CreateLearningGoalHandler(ToolHandler):
    handler_key = "create_learning_goal"

    async def execute(self, *, arguments: dict, context: HandlerContext):
        service = LearningService(session=context.session)

        try:
            goal = await service.create_learning_goal(
                user_id=context.user_id,
                title=arguments["title"],
                description=arguments.get("description"),
                target_date=(
                    date.fromisoformat(arguments["target_date"])
                    if arguments.get("target_date")
                    else None
                ),
            )

            return HandlerResult.success({
                "id": str(goal.id),
                "title": goal.title,
                "description": goal.description,
                "target_date": (
                    goal.target_date.isoformat()
                    if goal.target_date else None
                ),
                "status": goal.status,
            })

        except ValueError as exc:
            return HandlerResult.fail(str(exc))


class ListLearningGoalsHandler(ToolHandler):
    handler_key = "list_learning_goals"

    async def execute(self, *, arguments: dict, context: HandlerContext):
        service = LearningService(session=context.session)

        goals = await service.query_list_by_user_id(
            user_id=context.user_id
        )

        return HandlerResult.success([
            {
                "id": str(goal.id),
                "title": goal.title,
                "description": goal.description,
                "target_date": (
                    goal.target_date.isoformat()
                    if goal.target_date else None
                ),
                "status": goal.status,
            }
            for goal in goals
        ])


class UpdateLearningGoalHandler(ToolHandler):
    handler_key = "update_learning_goal"

    async def execute(self, *, arguments: dict, context: HandlerContext):
        service = LearningService(session=context.session)

        try:
            goal = await service.update_learning_goal(
                goal_id=UUID(arguments["goal_id"]),
                user_id=context.user_id,
                title=arguments.get("title"),
                description=arguments.get("description"),
                target_date=(
                    date.fromisoformat(arguments["target_date"])
                    if arguments.get("target_date")
                    else None
                ),
                status=arguments.get("status"),
            )

            if goal is None:
                return HandlerResult.fail("未找到对应的学习目标")

            return HandlerResult.success({
                "id": str(goal.id),
                "title": goal.title,
                "description": goal.description,
                "target_date": (
                    goal.target_date.isoformat()
                    if goal.target_date else None
                ),
                "status": goal.status,
            })

        except ValueError as exc:
            return HandlerResult.fail(str(exc))