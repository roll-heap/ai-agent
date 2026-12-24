from typing import Annotated, AsyncGenerator

from fastapi import Depends, Request, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from learning_companion.infrastructure.persistence.repository import KnowledgeDocumentVersionRepository, \
    KnowledgeChunkRepository
from learning_companion.infrastructure.storage.file_storage import FileStorage
from learning_companion.services.conversation.conversation_service import ConversationService
from learning_companion.services.conversation.conversation_summary_service import ConversationSummaryService
from learning_companion.services.knowledge.knowledge_file_service import KnowledgeFileService
from learning_companion.services.knowledge.knowledge_processing_service import KnowledgeProcessingService
from learning_companion.services.knowledge.knowledge_service import KnowledgeService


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

def get_file_storage(request: Request) -> FileStorage:
    """获取应用级文件存储实例。"""
    file_storage = getattr(request.app.state, "file_storage", None,)
    if file_storage is None:
        raise HTTPException(status_code=503, detail="文件存储服务尚未启用",)
    return file_storage

FileStorageDep = Annotated[FileStorage, Depends(get_file_storage),]

def get_knowledge_file_service(session: DatabaseSession, file_storage: FileStorageDep) -> KnowledgeFileService:
    """获取知识文件服务。"""
    return KnowledgeFileService(session=session, file_storage=file_storage,)

KnowledgeFileServiceDep = Annotated[KnowledgeFileService, Depends(get_knowledge_file_service),]


def get_knowledge_processing_service(request: Request, session: DatabaseSession, file_storage: FileStorageDep) -> KnowledgeProcessingService:
    """
    构造知识文档处理服务。

    应用级组件从 app.state 获取；
    Repository 和 Service 使用当前请求的 Session。
    """

    knowledge_service = KnowledgeService(session=session,)
    knowledge_file_service = get_knowledge_file_service(session=session, file_storage=file_storage)
    version_repository = KnowledgeDocumentVersionRepository(session=session,)
    chunk_repository = KnowledgeChunkRepository(session=session)
    return KnowledgeProcessingService(
        knowledge_service=knowledge_service,
        knowledge_file_service=knowledge_file_service,
        version_repository=version_repository,
        chunk_repository=chunk_repository,
        parser=request.app.state.document_parser,
        chunker=request.app.state.document_chunker,
    )

KnowledgeProcessingServiceDep = Annotated[KnowledgeProcessingService, Depends(get_knowledge_processing_service)]