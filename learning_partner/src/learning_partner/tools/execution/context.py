from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Mapping, Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession


@dataclass(frozen=True, slots=True)
class HandlerContext:
    """调用工具处理器时的上下文"""
    user_id:str
    session:AsyncSession
    conversation_id:UUID
    user_message:str|None=None
    state:Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        # 浅只读映射：不允许Handler修改顶层State字段
        object.__setattr__(
            self,
            "state",
            MappingProxyType(dict(self.state))
        )