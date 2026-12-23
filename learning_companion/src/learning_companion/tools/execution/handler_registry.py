import re

from learning_companion.tools.execution.exceptions import (
    ToolHandlerRegistrationError,
)


class HandlerRegistry:
    """手动维护内部工具 Handler 注册表。"""

    HANDLER_KEY_PATTERN = re.compile(r"^[a-z][a-z0-9_]*$")

    def __init__(self):
        self._handlers = {}

    def register(self, handler_key: str, handler) -> None:
        if not self.HANDLER_KEY_PATTERN.fullmatch(handler_key):
            raise ToolHandlerRegistrationError(f"非法 handler_key：{handler_key}")
        if handler_key in self._handlers:
            raise ToolHandlerRegistrationError(f"Handler 已经注册：{handler_key}")
        if not callable(getattr(handler, "execute", None)):
            raise ToolHandlerRegistrationError(f"Handler 缺少可调用的 execute：{handler_key}")
        self._handlers[handler_key] = handler

    def get(self, handler_key: str):
        return self._handlers.get(handler_key)

    def contains(self, handler_key: str) -> bool:
        return handler_key in self._handlers

    def list_keys(self) -> tuple[str, ...]:
        return tuple(self._handlers.keys())