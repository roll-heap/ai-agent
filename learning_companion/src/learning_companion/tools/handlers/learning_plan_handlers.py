from uuid import UUID

from learning_companion.services.learning.learning_service import LearningService
from learning_companion.tools.execution import (
    HandlerContext,
    HandlerResult,
    StateUpdate,
    ToolHandler,
)


def is_explicit_plan_confirmation(user_message: str) -> bool:
    confirmation_phrases = {
        "确认",
        "确认创建",
        "确认保存",
        "确认执行",
        "同意",
        "同意创建",
        "按这个方案创建",
        "就按这个计划创建",
    }

    return user_message.strip() in confirmation_phrases


class PrepareLearningPlanHandler(ToolHandler):
    handler_key = "prepare_learning_plan"

    async def execute(self, *, arguments: dict, context: HandlerContext):
        service = LearningService(session=context.session)

        try:
            draft = await service.prepare_learning_plan(
                goal_id=UUID(arguments["goal_id"]),
                user_id=context.user_id,
                title=arguments["title"],
                description=arguments.get("description"),
                stages=arguments["stages"],
            )

            return HandlerResult.success(
                {
                    "message": (
                        "学习计划草案已生成，尚未写入数据库。"
                        "请向用户展示草案并等待明确确认。"
                    ),
                    "draft": draft,
                },
                state_updates=(
                    StateUpdate(
                        key="pending_learning_plan",
                        value=draft,
                    ),
                ),
            )

        except ValueError as exc:
            return HandlerResult.fail(str(exc))


class CancelPendingLearningPlanHandler(ToolHandler):
    handler_key = "cancel_pending_learning_plan"

    async def execute(self, *, arguments: dict, context: HandlerContext):

        draft = context.state.get("pending_learning_plan")

        if draft is None:
            message = "当前没有待确认的学习计划，请先生成计划草案。"
        else:
            message = "已取消当前待确认的学习计划。"

        return HandlerResult.success(
            {"message": message},
            state_updates=(
                StateUpdate(
                    key="pending_learning_plan",
                    value=None,
                ),
            ),
        )


class ConfirmCreateLearningPlanHandler(ToolHandler):
    handler_key = "confirm_create_learning_plan"

    async def execute(self, *, arguments: dict, context: HandlerContext):

        if not is_explicit_plan_confirmation(
            context.user_message or ""
        ):
            return HandlerResult.fail(
                "当前消息不是明确的计划创建确认，请等待用户明确确认。"
            )

        pending_plan = context.state.get("pending_learning_plan")

        if not pending_plan:
            return HandlerResult.fail(
                "当前没有等待确认的学习计划草案，请先生成计划草案。"
            )

        service = LearningService(session=context.session)

        plan, stages = await service.create_learning_plan(
            goal_id=UUID(pending_plan["goal_id"]),
            user_id=context.user_id,
            title=pending_plan["title"],
            description=pending_plan.get("description"),
            stages=pending_plan["stages"],
        )

        return HandlerResult.success(
            {
                "id": str(plan.id),
                "goal_id": str(plan.goal_id),
                "title": plan.title,
                "description": plan.description,
                "stages": [
                    {
                        "stage_name": stage.stage_name,
                        "learning_content": stage.learning_content,
                        "expected_outcome": stage.expected_outcome,
                        "stage_order": stage.stage_order,
                    }
                    for stage in stages
                ],
            },
            state_updates=(
                StateUpdate(
                    key="pending_learning_plan",
                    value=None,
                ),
            ),
        )