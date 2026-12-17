from fastapi import APIRouter

from learning_companion.api.routes.chat import chat_route
from learning_companion.api.routes.conversation import conversation_route
from learning_companion.api.routes.database import database_route

api_router = APIRouter()

api_router.include_router(chat_route)
api_router.include_router(database_route)
api_router.include_router(conversation_route)