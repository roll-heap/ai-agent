import re

from learning_companion.infrastructure.registry.registry import Registry
from learning_companion.tools.execution.contracts import ToolHandler
from learning_companion.tools.execution.exceptions import ToolHandlerRegistrationError


class HandlerRegistry:
    """工具 Handler 注册业务适配层，底层复用基础设施通用 Registry。"""

    HANDLER_KEY_PATTERN = re.compile(r"^[a-z][a-z0-9_]*$")

    def __init__(self):
        self._registry: Registry[str, ToolHandler] = Registry(
            base_class=ToolHandler,
            package=None,
        )

    def register(self, handler_key: str, handler: ToolHandler) -> None:
        if not isinstance(handler_key, str) or not self.HANDLER_KEY_PATTERN.fullmatch(handler_key):
            raise ToolHandlerRegistrationError(f"非法 handler_key：{handler_key}")
        try:
            self._registry.register(key=handler_key, item=handler)
        except ValueError as exc:
            raise ToolHandlerRegistrationError(str(exc)) from exc

    def get(self, handler_key: str) -> ToolHandler | None:
        if not self._registry.supports(handler_key):
            return None
        return self._registry.get(handler_key)

    def contains(self, handler_key: str) -> bool:
        return self._registry.supports(handler_key)

    def list_keys(self) -> tuple[str, ...]:
        return self._registry.keys
