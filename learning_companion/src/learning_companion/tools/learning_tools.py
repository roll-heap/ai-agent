from datetime import date
from typing import Annotated, cast, Generic, TypeVar
from uuid import UUID

from langchain_core.tools import tool
from langgraph.prebuilt import ToolRuntime
from pydantic import Field, BaseModel

from learning_companion.agent.context import ToolContext
from learning_companion.services.learning.learning_service import LearningService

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


