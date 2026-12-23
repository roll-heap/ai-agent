from uuid import UUID

from fastapi import Request, APIRouter, HTTPException
from langchain_core.messages import HumanMessage
from loguru import logger
from pydantic import BaseModel, ConfigDict

from learning_companion.api.dependencies import ConversationServiceDep, DatabaseSession, \
    ConversationSummaryServiceDep
from learning_companion.infrastructure.persistence.repository import ToolRepository
from learning_companion.tools.catalog import ToolCatalog
from learning_companion.tools.search.tool_search import ToolExecutionSession

chat_route = APIRouter()

class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: str
    user_id: str
    conversation_id:UUID

@chat_route.post("/chat")
async def chat(
        request:Request,
        chat_vo: ChatRequest,
        session: DatabaseSession,
        conversation_service:ConversationServiceDep,
        conversation_summary_service:ConversationSummaryServiceDep,
):
    # ==================================================
    # 1. 获取当前用户会话
    # ==================================================

    # 注意：这里暂时沿用当前项目 ChatRequest 的 user_id。
    # 该值目前来自客户端，不能视为可信身份。
    # 项目接入统一 Mock 身份依赖后，应替换为依赖注入得到的 user_id。
    logger.info(f"开始对话，conversation_id：{chat_vo.conversation_id},对话内容：{chat_vo.message}")
    # 根据会话ID和当前用户ID查询会话，校验会话归属
    conversation = await conversation_service.get_conversation(conversation_id=chat_vo.conversation_id, user_id=chat_vo.user_id)
    # 会话不存在或不属于当前用户，统一返回404
    if conversation is None:
        raise HTTPException(status_code=404, detail="会话不存在")
    # 已归档会话禁止继续对话
    if conversation.status == "archived":
        raise HTTPException(status_code=409, detail="会话已归档，禁止继续对话")
    # ==================================================
    # 2. 构建 LangGraph Config
    # ==================================================
    config = {
        "configurable": {
            "thread_id": str(conversation.thread_id)
        }
    }
    # ==================================================
    # 3. 构建本次请求的工具依赖
    # ==================================================
    tool_repository = ToolRepository(session=session)
    tool_catalog = ToolCatalog(repository=tool_repository)
    # 每次Graph invocation都创建独立的披露会话
    too_execution_session = ToolExecutionSession()
    # ==================================================
    # 4. 构建 LangGraph 输入
    # ==================================================
    human_message = {
        "messages": [HumanMessage(content=chat_vo.message)]
    }
    # langGraph运行时上下文，在tool中可以通过此上下文获取对应的信息
    context = {
        # 可信身份：后续替换为统一身份依赖提供的值
        "user_id":chat_vo.user_id,
        # 当前请求级数据库 Session
        "session":session,
        # 当前业务会话 ID
        "conversation_id":conversation.id,
        # 当前用户原始消息
        "user_message":chat_vo.message,
        # 当前请求级工具目录
        "tool_catalog":tool_catalog,
        # 当前 invocation 独立的披露状态
        "tool_execution_session":too_execution_session,
        # 应用级无状态服务
        "tool_search":request.app.state.tool_search,
        "tool_dispatcher":request.app.state.tool_dispatcher

    }
    logger.info(f"开始调用模型：conversation_id:{chat_vo.conversation_id}, user_id:{chat_vo.user_id}")
    graph = request.app.state.tutor_graph
    result = await graph.ainvoke(input=human_message, config=config, context=context)
    agent_state = await graph.aget_state(config)
    logger.info(f"当前 pending_learning_plan: {agent_state.values.get("pending_learning_plan")}")

    # 先注释摘要，有点耗时
    # try:
    #     await conversation_summary_service.summarize(conversation_id=conversation.id, user_id=chat_vo.user_id)
    # except Exception as e:
    #     logger.exception(f"生成摘要异常，{str(e)}")

    return {"response": result["messages"][-1].text}