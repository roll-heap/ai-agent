"""State schema for the learning tutor workflow."""
from typing import TypedDict, Annotated

from langchain_core.messages import AnyMessage
from langgraph.graph import add_messages


class TutorState(TypedDict):
    """
    - TypedDict：定义 Graph 状态结构。
    - messages：保存当前对话消息。
    - add_messages：LangGraph 提供的消息合并函数，负责将节点返回的消息合并到 State 中
    """
    messages:Annotated[list[AnyMessage], add_messages]
