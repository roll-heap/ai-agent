"""State schema for the learning tutor workflow."""
from typing import TypedDict, Annotated, NotRequired, Any

from langchain_core.messages import AnyMessage
from langgraph.graph import add_messages


class TutorState(TypedDict):
    """
    LangGraph 工作流状态。
    messages:
        当前对话消息。
    pending_learning_plan:
        待用户确认的学习计划草案。
        草案保存在 checkpointer 管理的 Graph State 中。

    - TypedDict：定义 Graph 状态结构。
    - messages：保存当前对话消息。
    - add_messages：LangGraph 提供的消息合并函数，负责将节点返回的消息合并到 State 中
    """
    messages:Annotated[list[AnyMessage], add_messages]
    pending_learning_plan: NotRequired[dict[str, Any] | None]