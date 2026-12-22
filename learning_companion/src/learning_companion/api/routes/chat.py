from uuid import UUID

from fastapi import Request, APIRouter, HTTPException
from langchain_core.messages import HumanMessage
from loguru import logger
from pydantic import BaseModel, ConfigDict

from learning_companion.api.dependencies import ConversationServiceDep, DatabaseSession, \
    ConversationSummaryServiceDep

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
    logger.info(f"开始对话，conversation_id：{chat_vo.conversation_id},对话内容：{chat_vo.message}")
    # 1、根据会话ID和当前用户ID查询会话，校验会话归属
    conversation = await conversation_service.get_conversation(conversation_id=chat_vo.conversation_id, user_id=chat_vo.user_id)
    # 2、会话不存在或不属于当前用户，统一返回404
    if conversation is None:
        raise HTTPException(status_code=404, detail="会话不存在")
    # 3、已归档会话禁止继续对话
    if conversation.status == "archived":
        raise HTTPException(status_code=409, detail="会话已归档，禁止继续对话")
    # 4、从数据库读取thread_id，不能使用客户端传入的值
    config = {
        "configurable": {
            "thread_id": str(conversation.thread_id)
        }
    }
    # 5、组装HumanMessage
    human_message = {
        "messages": [HumanMessage(content=chat_vo.message)]
    }
    # 6、langGraph运行时上下文，在tool中可以通过此上下文获取对应的信息
    context = {
        "user_id":chat_vo.user_id,
        "session":session,
        "conversation_id":conversation.id,
        "user_message":chat_vo.message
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