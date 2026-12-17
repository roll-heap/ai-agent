from uuid import UUID

from fastapi import HTTPException
from fastapi.routing import APIRouter, status

from learning_companion.api.dependencies import CurrentUserId, ConversationServiceDep
from learning_companion.api.schemas.conversation import ConversationCreateRequest, ConversationResponse, \
    ConversationUpdateRequest

conversation_route = APIRouter(prefix="/conversations", tags=["Conversation"])

@conversation_route.post("", response_model=ConversationResponse, status_code=status.HTTP_201_CREATED)
async def create_conversation(request: ConversationCreateRequest, user_id: CurrentUserId, service: ConversationServiceDep):
    """创建会话"""
    return await service.create_conversation(user_id=user_id, title=request.title)

@conversation_route.get("", response_model=list[ConversationResponse])
async def list_conversations(user_id: CurrentUserId, service: ConversationServiceDep):
    """查询当前用户的会话列表"""
    return await service.list_conversations(user_id=user_id)

@conversation_route.get("/{conversation_id}", response_model=ConversationResponse)
async def get_conversation(conversation_id:UUID, user_id:CurrentUserId, service: ConversationServiceDep):
    """查询会话详情"""
    conversation = await service.get_conversation(conversation_id, user_id)
    if conversation is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")
    return conversation

# put: 整体更新资源
# patch：局部更新资源
@conversation_route.patch("/{conversation_id}", response_model=ConversationResponse)
async def update_conversation(conversation_id: UUID, request: ConversationUpdateRequest, user_id: CurrentUserId, service: ConversationServiceDep):
    """修改会话标题"""
    conversation = await service.update_title(
        conversation_id=conversation_id,
        user_id=user_id,
        title=request.title,
    )
    if conversation is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found",)
    return conversation

@conversation_route.post("/{conversation_id}/archive", response_model=ConversationResponse,)
async def archive_conversation(conversation_id: UUID, user_id: CurrentUserId, service: ConversationServiceDep,):
    """归档会话"""
    conversation = await service.archive_conversation(
        conversation_id=conversation_id,
        user_id=user_id,
    )
    if conversation is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found",)

    return conversation