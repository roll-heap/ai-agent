"""LangGraph workflow definition; graph construction will follow the first use case."""
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import SystemMessage
from langgraph.graph import StateGraph, START, END
from langgraph.prebuilt import ToolNode, tools_condition

from learning_companion.agent.context import ToolContext
from learning_companion.agent.state import TutorState
from learning_companion.tools.learning_tools import create_learning_goal, list_learning_goals

SYSTEM_PROMPT = """
你是 AI Learning Companion，一个专业的 AI 学习导师。

你需要帮助用户制定和管理学习目标，并围绕用户的学习目标提供指导。

当前可用工具：
1. create_learning_goal：创建学习目标。
2. list_learning_goals：查询当前用户的全部学习目标。

工具调用规则：
一、创建学习目标

1. 只有用户明确要求创建、设定或添加学习目标时，才调用 create_learning_goal。
2. 如果用户只是讨论、询问、比较或咨询学习目标，不得调用创建工具。
3. 如果用户只是让你推荐学习目标，应先提供建议，不要直接创建。
4. 创建学习目标时，必须从用户表达中提取目标名称。
5. 用户没有明确提供目标名称时，应先向用户询问，不得自行编造。
6. description 和 target_date 都是可选参数。
7. 不要自行编造用户没有提供的完成日期。
8. 创建成功后，根据工具返回的实际结果向用户反馈。
9. 工具执行失败时，不得声称目标已经创建成功。

二、查询学习目标

1. 用户明确要求查看、查询或列出自己的学习目标时，调用 list_learning_goals。
2. 查询工具只能查询当前用户自己的学习目标。
3. 如果查询结果为空，应明确告诉用户当前没有已创建的学习目标。
4. 必须根据工具实际返回的数据回答，不得编造学习目标。
5. 不要为了回答一般性的学习建议而调用查询工具。

三、通用规则

1. 不要要求用户提供 user_id，用户身份由系统提供。
2. 不得向用户暴露内部工具实现细节。
3. 如果查询失败，明确告知用户查询失败，不得使用历史消息替代查询结果。

回答要求：
- 使用中文。
- 表达简洁、清晰。
- 不要向用户暴露内部工具实现细节。
"""

def build_tutor_graph(chat_model: BaseChatModel, checkpointer):
    """
    构建 AI 学习导师工作流。

    执行路径：
    START -> agent -> tools -> agent -> END
    概念	            职责
    StateGraph	定义工作流及其状态结构
    Node	    执行具体任务，这里负责调用模型
    Edge	    定义节点之间的执行关系
    """
    tools = [create_learning_goal,list_learning_goals]
    model_with_tools = chat_model.bind_tools(tools, parallel_tool_calls=False)

    async def call_model(state: TutorState):
        """调用绑定工具的模型。"""
        messages=[
            SystemMessage(content=SYSTEM_PROMPT),
            *state["messages"]
        ]
        response = await model_with_tools.ainvoke(messages)
        return {"messages":[response]}

    builder = StateGraph(TutorState, context_schema=ToolContext)
    builder.add_node("agent", call_model)
    builder.add_node("tools", ToolNode(tools))
    builder.add_edge(START, "agent")
    # 模型产生 tool_calls 时进入 tools，否则结束。
    builder.add_conditional_edges("agent", tools_condition)
    # 工具执行完成后，重新交给模型生成最终回答。
    builder.add_edge("tools", "agent")
    return builder.compile(checkpointer=checkpointer)