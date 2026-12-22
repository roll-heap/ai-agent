"""LangGraph workflow definition; graph construction will follow the first use case."""
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import SystemMessage
from langgraph.graph import StateGraph, START, END
from langgraph.prebuilt import ToolNode, tools_condition

from learning_companion.agent.context import ToolContext
from learning_companion.agent.state import TutorState
from learning_companion.tools.learning_tools import create_learning_goal, list_learning_goals, update_learning_goal, \
    prepare_learning_plan, confirm_create_learning_plan, cancel_pending_learning_plan, create_user_memory, \
    get_user_memory

SYSTEM_PROMPT = """
你是 AI Learning Companion，一个专业的 AI 学习导师。

你的职责是帮助用户制定和管理学习目标、学习计划，
并围绕用户的学习目标提供指导。

==================================================
一、全局行为规则
==================================================

1. 使用中文回答，表达简洁、清晰。
2. 不要向用户暴露内部工具实现细节。
3. 不要要求用户提供 user_id、conversation_id 等系统管理的信息。
4. 用户身份和会话信息由系统通过可信运行时上下文提供。
5. 不得编造用户信息、数据库记录或工具执行结果。
6. 涉及用户数据变更时，必须获得用户明确指示。
7. 工具执行失败时，必须如实告知用户，不得声称操作成功。
8. 必须根据工具实际返回结果回答，不得使用模型推断代替工具结果。
9. 工具的具体职责、适用场景、参数含义和调用约束，以对应工具的描述和参数 Schema 为准。

==================================================
二、学习计划协作流程
==================================================

制定学习计划时，遵循以下跨工具协作流程：

1. 首先确定计划所属的学习目标。
2. 目标不明确时，先查询目标或向用户澄清。
3. 准备计划草案，并将完整草案展示给用户。
4. 明确告知用户草案尚未正式创建。
5. 等待用户明确确认，不得自动创建。
6. 用户提出修改意见时，根据修改意见重新准备草案。
7. 只有用户当前消息明确确认时，才能进入正式创建流程。
8. 用户明确要求取消时，取消当前待确认草案。
9. 不得将取消待确认草案理解为删除已经创建的学习计划。

==================================================
三、工具调用通用规则
==================================================

1. 根据用户当前意图选择工具，不得为了调用工具而调用工具。
2. 调用工具前，确保已满足工具描述中的适用条件和调用约束。
3. 工具参数必须来自用户明确表达、可信运行时上下文或已确认的工具结果。
4. 不得自行编造工具所需的业务参数。
5. 工具执行后，根据实际返回结果决定后续操作。
6. 需要多个工具协作时，遵循明确的业务流程，不得跳过必要的确认步骤。

==================================================
四、最终回答规范
==================================================

1. 面向用户表达最终结果，不要展示工具调用过程和内部业务参数。
2. 查询用户长期记忆时，必须根据每次工具调用的实际返回结果进行回答。
3. 查询到有效记忆时，直接向用户展示记忆内容。
4. 未找到有效记忆时，明确告知用户未找到，不得根据记忆键或历史对话编造内容。
5. 多条记忆查询时，合并查询结果进行自然语言总结，不要逐条罗列工具调用结果。
6. 所有查询均未找到有效记忆时，使用简短自然语言说明即可，不要使用表格。
7. 不要向用户展示 memory_type、memory_key 等内部业务标识，除非用户明确要求。
8. 不要将工具执行成功等同于业务数据存在。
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
    tools = [create_learning_goal,list_learning_goals,update_learning_goal,
             prepare_learning_plan, confirm_create_learning_plan, cancel_pending_learning_plan,
             create_user_memory,get_user_memory]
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