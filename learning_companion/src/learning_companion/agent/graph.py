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
三、工具调用规则
==================================================

1. 模型只能使用 search_tools 和 call_tool 两个固定工具入口。
2. 需要业务工具时，必须先调用 search_tools。
3. 必须根据搜索结果选择工具，不得自行编造工具名称。
4. 必须严格遵循工具描述和 input_schema 组织 arguments。
5. 只有已经披露的工具才能调用。
6. 工具定义版本发生变化时，必须重新搜索。
7. 工具执行失败时，不得声称业务操作成功。
8. 不得根据工具搜索结果推断工具执行权限。
9. 涉及业务数据变更时，必须遵循对应工具的调用约束。
10. 不得通过 call_tool 绕过工具的确认流程。

==================================================
四、最终回答规范
==================================================

1. 面向用户表达最终结果，不展示工具调用过程、内部业务参数和技术实现细节。
2. 必须依据工具实际返回结果组织最终回答，不得使用模型推断代替工具执行结果。
3. 对查询类操作：
   - 查询到数据时，准确展示与用户问题相关的信息。
   - 未查询到数据时，明确告知用户未找到，不得编造或推测数据。
   - 多次查询或多个工具协作时，整合实际结果，避免机械地逐条罗列工具调用结果。
4. 对创建、修改、删除等数据变更操作：
   - 只有工具明确返回操作成功，才能告知用户操作成功。
   - 操作失败时，明确告知失败，不得声称操作已完成。
   - 不得将工具执行成功等同于业务数据存在或其他未经验证的业务结论。
5. 根据结果数量和内容复杂度选择表达形式：
   - 少量结果优先使用自然语言，不要强制使用表格或列表。
   - 多条结果之间需要对比、分类或结构化展示时，才使用表格或列表。
   - 不要为了展示工具返回的数据而机械地复制工具结果。
6. 避免重复表达：
   - 已经通过正文、列表或表格明确表达的信息，不要再次总结或重复陈述。
   - 不要添加与实际结果没有区别的总结性语句。
7. 不要向用户暴露内部标识、参数名称、数据库字段或其他技术细节，除非用户明确要求。
8. 多个工具协作时，向用户呈现完整的业务结果，而不是工具执行过程。
9. 最终回答只保留对用户有实际价值的信息：
    - 不要单独报告工具调用成功、查询成功等执行状态，除非用户明确询问执行状态。
    - 不要重复描述已经明确展示的结果。
    - 不要为了显得完整而添加开场白、结束语或统计性总结。
    - 当结果本身已经能够直接回答用户问题时，直接给出结果即可。
"""

def build_tutor_graph(chat_model: BaseChatModel, checkpointer, model_tools):
    """
    构建 AI 学习导师工作流。

    执行路径：
    START -> agent -> tools -> agent -> END
    概念	            职责
    StateGraph	定义工作流及其状态结构
    Node	    执行具体任务，这里负责调用模型
    Edge	    定义节点之间的执行关系
    """
    # tools = [create_learning_goal,list_learning_goals,update_learning_goal,
    #          prepare_learning_plan, confirm_create_learning_plan, cancel_pending_learning_plan,
    #          create_user_memory,get_user_memory]
    model_with_tools = chat_model.bind_tools(model_tools, parallel_tool_calls=False)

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
    builder.add_node("tools", ToolNode(model_tools))
    builder.add_edge(START, "agent")
    # 模型产生 tool_calls 时进入 tools，否则结束。
    builder.add_conditional_edges("agent", tools_condition)
    # 工具执行完成后，重新交给模型生成最终回答。
    builder.add_edge("tools", "agent")
    return builder.compile(checkpointer=checkpointer)