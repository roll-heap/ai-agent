"""工具相关契约"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, ClassVar, Literal
from uuid import UUID

from learning_companion.tools.execution.context import HandlerContext


@dataclass(frozen=True, slots=True)
class StateUpdate:
    key: Literal["pending_learning_plan"]
    value: Any = None


@dataclass(frozen=True, slots=True)
class HandlerResult:
    success: bool
    data: Any = None
    error: str | None = None
    state_updates: tuple[StateUpdate, ...] = field(default_factory=tuple)

    @classmethod
    def ok(cls, data: Any = None, state_updates: tuple[StateUpdate, ...] = ()) -> "HandlerResult":
        return cls(success=True, data=data, state_updates=state_updates)

    @classmethod
    def fail(cls, error: str) -> "HandlerResult":
        return cls(success=False, error=error)


class ToolHandler(ABC):
    """内部工具 Handler 抽象契约。"""

    handler_key: ClassVar[str]

    @abstractmethod
    async def execute(self, *, arguments: dict[str, Any], context: HandlerContext,) -> HandlerResult:
        """执行工具业务逻辑。"""
        raise NotImplementedError


@dataclass(frozen=True, slots=True)
class ToolExecutionResult:
    tool_id: UUID
    tool_name: str
    tool_version: int
    success: bool
    data: Any = None
    error: str | None = None
    state_updates: tuple[StateUpdate, ...] = field(default_factory=tuple)

    @classmethod
    def ok(cls, tool_id: UUID, tool_name: str, tool_version: int, data: Any = None, state_updates: tuple[StateUpdate, ...] = field(default_factory=tuple)):
        return cls(tool_id=tool_id, tool_name=tool_name, tool_version=tool_version, success=True, data=data, state_updates=state_updates)

    @classmethod
    def fail(cls, tool_id: UUID, tool_name: str, tool_version: int, error: str|None = None,
           state_updates: tuple[StateUpdate, ...] = field(default_factory=tuple)):
        return cls(tool_id=tool_id, tool_name=tool_name, tool_version=tool_version, success=False, error=error,
                   state_updates=state_updates)
