from learning_companion.tools.execution import HandlerRegistry

from learning_companion.tools.handlers.learning_goal_handlers import (
    CreateLearningGoalHandler,
    ListLearningGoalsHandler,
    UpdateLearningGoalHandler,
)

from learning_companion.tools.handlers.learning_plan_handlers import (
    PrepareLearningPlanHandler,
    ConfirmCreateLearningPlanHandler,
    CancelPendingLearningPlanHandler,
)

from learning_companion.tools.handlers.user_memory_handlers import (
    CreateUserMemoryHandler,
    GetUserMemoryHandler,
)


def create_handler_registry() -> HandlerRegistry:
    registry = HandlerRegistry()

    registry.register(
        "create_learning_goal",
        CreateLearningGoalHandler(),
    )
    registry.register(
        "list_learning_goals",
        ListLearningGoalsHandler(),
    )
    registry.register(
        "update_learning_goal",
        UpdateLearningGoalHandler(),
    )
    registry.register(
        "prepare_learning_plan",
        PrepareLearningPlanHandler(),
    )
    registry.register(
        "confirm_create_learning_plan",
        ConfirmCreateLearningPlanHandler(),
    )
    registry.register(
        "cancel_pending_learning_plan",
        CancelPendingLearningPlanHandler(),
    )
    registry.register(
        "create_user_memory",
        CreateUserMemoryHandler(),
    )
    registry.register(
        "get_user_memory",
        GetUserMemoryHandler(),
    )

    return registry