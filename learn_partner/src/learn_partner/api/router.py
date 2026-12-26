from fastapi import APIRouter

from learn_partner.api.routes.chat import chat_route
from learn_partner.api.routes.conversation import conversation_route
from learn_partner.api.routes.database import database_route
from learn_partner.api.routes.knowledge import knowledge_route

api_router = APIRouter()

api_router.include_router(chat_route)
api_router.include_router(database_route)
api_router.include_router(conversation_route)
api_router.include_router(knowledge_route)
