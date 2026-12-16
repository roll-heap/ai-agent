"""LangGraph workflow definition; graph construction will follow the first use case."""
from langchain_core.language_models import BaseChatModel
from langgraph.graph import StateGraph, START, END

from learning_companion.agent.state import TutorState


def build_tutor_graph(chat_model: BaseChatModel, checkpointer):
    """
    概念	            职责
    StateGraph	定义工作流及其状态结构
    Node	    执行具体任务，这里负责调用模型
    Edge	    定义节点之间的执行关系
    """
    async def call_model(state: TutorState):
        response = await chat_model.ainvoke(state["messages"])
        return {"messages":[response]}

    builder = StateGraph(TutorState)
    builder.add_node("chat", call_model)
    builder.add_edge(START, "chat")
    builder.add_edge("chat", END)
    return builder.compile(checkpointer=checkpointer)