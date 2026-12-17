from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field, ConfigDict


class ConversationCreateRequest(BaseModel):
    """创建会话请求"""
    title: str|None=Field(default=None, max_length=200)

class ConversationUpdateRequest(BaseModel):
    """修改会话请求"""
    title: str|None = Field(default=None, max_length=200)

class ConversationResponse(BaseModel):
    """会话响应"""
    # 允许 Pydantic 直接从 SQLAlchemy ORM 对象读取属性并构建响应。
    model_config = ConfigDict(from_attributes=True)

    id:UUID
    title: str|None
    status: str
    created_at: datetime
    update_at: datetime