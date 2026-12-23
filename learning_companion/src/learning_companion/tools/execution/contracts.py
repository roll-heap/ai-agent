"""工具相关契约"""

from dataclasses import dataclass, field
from typing import Any, Literal, Protocol, Mapping
from uuid import UUID

from learning_companion.tools.execution.context import HandlerContext


@dataclass(frozen=True, slots=True)
class StateUpdate:
    key: Literal["pending_learning_plan"]
    value:Any = None


@dataclass(frozen=True, slots=True)
class HandlerResult:
    success:bool
    data:Any = None
    error:str|None = None
    state_updates:tuple[StateUpdate, ...]=field(default_factory=tuple)

    @classmethod
    def success(cls, data: Any=None, state_updates:tuple[StateUpdate] = ()) -> "HandlerResult":
        return cls(success=True, data=data, state_updates=state_updates)

    @classmethod
    def fail(cls, error:str) -> "HandlerResult":
        return cls(success=False, error=error)

class ToolHandler(Protocol):
    async def execute(self, *, arguments: Mapping[str, Any], context: HandlerContext) -> HandlerResult:
        ...

@dataclass(frozen=True, slots=True)
class ToolExecutionResult:
    tool_id:UUID
    tool_name:str
    tool_version:int
    success:bool
    data:Any = None
    error:str|None = None
    state_updates:tuple[StateUpdate, ...] = field(default_factory=tuple)
