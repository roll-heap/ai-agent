from typing import Annotated, AsyncGenerator

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from learning_companion.services.conversation.conversation_service import ConversationService
from learning_companion.services.conversation.conversation_summary_service import ConversationSummaryService


async def get_database_session(request: Request) -> AsyncGenerator[AsyncSession, None]:
    """
    获取请求级数据库Session，并统一管理请求事务和Session生命周期。
    请求正常完成时提交，发生异常时回滚。
    :param request:
    :return:
    """
    session_factory = request.app.state.session_factory
    async with session_factory() as session:
        # async with这里提交了事物
        async with session.begin():
            yield session

# 在响应发送前结束事务，确保提交失败时不会向客户端返回成功响应。
DatabaseSession = Annotated[AsyncSession, Depends(get_database_session, scope="function")]

def get_current_user_id() -> str:
    """
    mock用户身份
    :return:
    """
    return "1001"

CurrentUserId = Annotated[str, Depends(get_current_user_id)]

def get_conversation_service(session: DatabaseSession) -> ConversationService:
    """获取ConversationService"""
    return ConversationService(session=session)

ConversationServiceDep = Annotated[ConversationService, Depends(get_conversation_service)]

def get_conversation_summary_service(request:Request, session:DatabaseSession) -> ConversationSummaryService:
    """
    获取ConversationSummaryService
    :param request:
    :param session:
    :return:
    """
    return ConversationSummaryService(
        session=session,
        checkpointer=request.app.state.checkpointer,
        chat_model=request.app.state.chat_model,
        model_name=request.app.state.settings.model.model_name
    )

ConversationSummaryServiceDep = Annotated[ConversationSummaryService, Depends(get_conversation_summary_service)]

