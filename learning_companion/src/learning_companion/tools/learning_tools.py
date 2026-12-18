from datetime import date
from typing import Annotated, cast, Generic, TypeVar, Literal
from uuid import UUID

from langchain_core.tools import tool
from langgraph.prebuilt import ToolRuntime
from loguru import logger
from pydantic import Field, BaseModel

from learning_companion.agent.context import ToolContext
from learning_companion.services.learning.learning_service import LearningService

LearningGoalStatus = Literal["active", "completed", "paused"]

T = TypeVar("T")

class ToolResponse(BaseModel, Generic[T]):
    success:bool
    data: T | None = None
    error:str | None=None

class LearningGoalData(BaseModel):
    id:UUID
    title:str
    description: str | None = None
    target_date: date | None = None
    status:str

@tool("create_learning_goal")
async def create_learning_goal(
        title: Annotated[str, Field(description="学习目标名称，必填，最多200个字符", min_length=1, max_length=200)],
        runtime: ToolRuntime,
        description: Annotated[str|None, Field(description="学习目标描述，可选")] = None,
        target_date:Annotated[date|None, Field(description="计划完成日期，格式为 YYYY-MM-DD，可选")] = None
) -> str:
    """
    为当前用户创建一个学习目标。只有用户明确要求创建、设定或添加学习目标时才调用。
    :param title:
    :param runtime:LangGraph 自动注入的运行时参数，不会进入模型看到的工具 Schema
    :param description:
    :param target_date:
    :return:
    """
    # 获取Graph注入的可信运行时上下文
    context = cast(ToolContext, runtime.context)
    user_id = context["user_id"]
    session = context["session"]
    learning_service = LearningService(session=session)
    try:
        goal = await learning_service.create_learning_goal(
            user_id=user_id,
            title=title,
            description=description,
            target_date=target_date
        )
        return ToolResponse[LearningGoalData](
            success=True,
            data=LearningGoalData(
                id=goal.id,
                title=goal.title,
                description=goal.description,
                target_date=goal.target_date,
                status=goal.status
            )
        ).model_dump_json(exclude_none=True)
    except ValueError as e:
        # exclude_none序列化时是否排除None值到json中
        return ToolResponse[LearningGoalData](success=False, error=str(e)).model_dump_json(exclude_none=True)


@tool("list_learning_goals")
async def list_learning_goals(runtime: ToolRuntime) -> str:
    """
    查询当前用户的全部学习目标，当用户明确询问、查看或列出自己的学习目标时调用
    :param runtime:
    :return:
    """
    # runtime.context 是 LangGraph 运行时注入的上下文，身份来源仍然是 Chat API 的可信身份依赖
    context = cast(ToolContext, runtime.context)
    user_id = context["user_id"]
    session = context["session"]
    learn_service = LearningService(session)
    try:
        goals = await learn_service.query_list_by_user_id(user_id=user_id)

        data = [LearningGoalData(
                    id=goal.id,
                    title=goal.title,
                    description=goal.description,
                    target_date=goal.target_date,
                    status=goal.status
                ) for goal in goals]
        return ToolResponse[list[LearningGoalData]](
            success=True,
            data=data
        ).model_dump_json(exclude_none=True)
    except Exception as e:
        # exclude_none序列化时是否排除None值到json中
        return ToolResponse[list[LearningGoalData]](success=False, error=str(e)).model_dump_json(exclude_none=True)

@tool("update_learning_goal")
async def update_learning_goal(
runtime: ToolRuntime,
    goal_id: Annotated[UUID, Field(description="需要修改的学习目标 UUID"),],
    title: Annotated[str | None, Field(description="新的学习目标名称，最多200个字符；不修改时不传"),] = None,
    description: Annotated[str | None, Field(description="新的学习目标描述；不修改时不传，传空字符串可清空描述"),] = None,
    target_date: Annotated[date | None, Field(description="新的计划完成日期，格式 YYYY-MM-DD；不修改时不传"),] = None,
    status: Annotated[LearningGoalStatus | None, Field(description="目标状态：active=进行中，completed=已完成，paused=已暂停；不修改时不传"),] = None,
) -> str:
    """
    更新当前用户指定的学习目标。
    必须获得明确的目标 UUID 和用户希望修改的字段。
    不允许修改其他用户的学习目标。
    """
    logger.info(f"调用update_learning_goal，开始修改学习计划："
                f"goal_id={goal_id},title={title},description={description},target_date={target_date},status={status}")
    context = cast(ToolContext, runtime.context)
    user_id = context["user_id"]
    session = context["session"]
    learning_service = LearningService(session=session)

    try:
        goal = await learning_service.update_learning_goal(
            goal_id=goal_id,
            user_id=user_id,
            title=title,
            description=description,
            target_date=target_date,
            status=status,
        )
        logger.info(f"调用update_learning_goal，修改学习计划：goal_id={goal_id},goal是否存在：{goal is not None}")

        if goal is not None:
            return ToolResponse[LearningGoalData](
                success=True,
                data=LearningGoalData(
                    id=goal.id,
                    title=goal.title,
                    description=goal.description,
                    target_date=goal.target_date,
                    status=goal.status,
                ),
            ).model_dump_json(exclude_none=True)
        else:
            logger.info("调用update_learning_goal，修改学习计划时未找到对应的学习计划")
            return ToolResponse[LearningGoalData](success=False, error="未找到对应的学习计划").model_dump_json(exclude_none=True)
    except ValueError as e:
        logger.exception("调用update_learning_goal，修改学习计划时报ValueError错")
        return ToolResponse[LearningGoalData](success=False, error=str(e),).model_dump_json(exclude_none=True)
    except Exception as ex:
        logger.exception("调用update_learning_goal，修改学习计划时报Exception错")
        return ToolResponse[LearningGoalData](success=False, error=f"更新学习目标时发生异常{str(ex)}",).model_dump_json(exclude_none=True)
