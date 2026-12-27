from uuid import UUID

from fastapi import Request, APIRouter, HTTPException
from langchain_core.exceptions import ModelAPIError, ModelConnectionError
from langchain_core.messages import HumanMessage
from loguru import logger
from pydantic import BaseModel, ConfigDict

from learn_partner.api.dependencies import ConversationServiceDep, DatabaseSession, \
    ConversationSummaryServiceDep
from learn_partner.infrastructure.persistence.repository import ToolRepository
from learn_partner.tools.catalog import ToolCatalog
from learn_partner.tools.search.tool_search import ToolExecutionSession

chat_route = APIRouter()

class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: str
    # 暂时先通过api接口传递，后续接入用户系统进行token验证后确认用户id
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
    tool_execution_session = ToolExecutionSession()
    # ==================================================
    # 4. 构建 LangGraph 输入
    # ==================================================
    human_message = {
        "messages": [HumanMessage(content=chat_vo.message)]
    }
    # langGraph运行时上下文，在tool中可以通过此上下文获取对应的信息
    context = {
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
        "tool_execution_session":tool_execution_session,
    }
    logger.info(f"开始调用模型：conversation_id:{chat_vo.conversation_id}, user_id:{chat_vo.user_id}")
    graph = request.app.state.tutor_graph
    try:
        result = await graph.ainvoke(input=human_message, config=config, context=context)
    except (ModelAPIError, ModelConnectionError) as exc:
        logger.error(
            "模型服务调用失败，conversation_id: {}, error: {}, upstream_status: {}",
            conversation.id, type(exc).__name__, getattr(exc, "status_code", None),
        )
        raise HTTPException(status_code=502, detail="模型服务暂时不可用，请稍后重试。") from exc
    agent_state = await graph.aget_state(config)
    logger.info(f"当前 pending_learning_plan: {agent_state.values.get("pending_learning_plan")}")

    # 先注释摘要，有点耗时
    # try:
    #     await conversation_summary_service.summarize(conversation_id=conversation.id, user_id=chat_vo.user_id)
    # except Exception as e:
    #     logger.exception(f"生成摘要异常，{str(e)}")

    return {"response": result["messages"][-1].text}
