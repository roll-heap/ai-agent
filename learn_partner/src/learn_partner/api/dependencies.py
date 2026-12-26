from typing import Annotated, AsyncGenerator

from fastapi import Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from learn_partner.infrastructure.storage.file_storage import FileStorage
from learn_partner.services.conversation.conversation_service import ConversationService
from learn_partner.services.conversation.conversation_summary_service import ConversationSummaryService
from learn_partner.services.knowledge.knowledge_upload_coordinator import (
    KNOWLEDGE_PIPELINE_VERSION,
    KnowledgeUploadCoordinator,
)


async def get_database_session(request: Request) -> AsyncGenerator[AsyncSession, None]:
    """获取请求级数据库 Session，并统一管理请求事务和 Session 生命周期。"""
    session_factory = request.app.state.session_factory
    async with session_factory() as session:
        async with session.begin():
            yield session


DatabaseSession = Annotated[AsyncSession, Depends(get_database_session, scope="function")]


def get_conversation_service(session: DatabaseSession) -> ConversationService:
    return ConversationService(session=session)


ConversationServiceDep = Annotated[ConversationService, Depends(get_conversation_service)]


def get_conversation_summary_service(
    request: Request,
    session: DatabaseSession,
) -> ConversationSummaryService:
    return ConversationSummaryService(
        session=session,
        checkpointer=request.app.state.checkpointer,
        chat_model=request.app.state.chat_model,
        model_name=request.app.state.settings.model.model_name,
    )


ConversationSummaryServiceDep = Annotated[
    ConversationSummaryService,
    Depends(get_conversation_summary_service),
]


def get_file_storage(request: Request) -> FileStorage:
    """获取应用级文件存储实例。"""
    file_storage = getattr(request.app.state, "file_storage", None)
    if file_storage is None:
        raise HTTPException(
            status_code=503,
            detail="文件存储服务尚未启用",
        )
    return file_storage


FileStorageDep = Annotated[FileStorage, Depends(get_file_storage)]


def get_knowledge_upload_coordinator(
    request: Request,
    file_storage: FileStorageDep,
) -> KnowledgeUploadCoordinator:
    """Coordinator 使用应用级 Session 工厂，不能复用 HTTP 请求事务。"""
    settings = request.app.state.settings
    return KnowledgeUploadCoordinator(
        session_factory=request.app.state.session_factory,
        file_storage=file_storage,
        max_upload_size_bytes=settings.oss.max_upload_size_bytes,
        pipeline_version=KNOWLEDGE_PIPELINE_VERSION,
    )


KnowledgeUploadCoordinatorDep = Annotated[
    KnowledgeUploadCoordinator,
    Depends(get_knowledge_upload_coordinator),
]
