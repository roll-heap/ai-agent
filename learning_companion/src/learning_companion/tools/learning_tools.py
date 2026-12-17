import json
from dataclasses import dataclass
from datetime import date
from typing import Annotated, cast

from langchain_core.tools import tool
from langgraph.prebuilt import ToolRuntime
from pydantic import Field

from learning_companion.agent.context import ToolContext
from learning_companion.services.learning.learning_service import LearningService

@dataclass
class ToolResult:
    success:bool
    error:str|None=None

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
    except ValueError as e:
        return json.dumps(
            {
                "success": False,
                "error": str(e),
            },
            ensure_ascii=False,
        )

    return json.dumps(
        {
            "success": True,
            "goal": {
                "id": str(goal.id),
                "title": goal.title,
                "description": goal.description,
                "target_date": (
                    goal.target_date.isoformat()
                    if goal.target_date
                    else None
                ),
                "status": goal.status,
            },
        },
        ensure_ascii=False,
    )
