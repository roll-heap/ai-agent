from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field, ConfigDict


class ConversationCreateRequest(BaseModel):
    """创建会话请求"""
    model_config = ConfigDict(extra="forbid")
    title: str|None=Field(default=None, max_length=200)
    user_id: str

class ConversationUpdateRequest(BaseModel):
    """修改会话请求"""
    # forbid: 拒绝客户端额外传入的字段，避免客户端误以为能够指定会话归属或 LangGraph 线程
    model_config = ConfigDict(extra="forbid")
    title: str|None = Field(..., max_length=200)
    user_id: str

class ConversationResponse(BaseModel):
    """会话响应"""
    # 允许 Pydantic 直接从 SQLAlchemy ORM 对象读取属性并构建响应。
    model_config = ConfigDict(from_attributes=True)

    id:UUID
    title: str|None
    status: str
    created_at: datetime
    updated_at: datetime