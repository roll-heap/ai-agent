from learning_companion.infrastructure.registry.registry import Registry
from learning_companion.tools import handlers
from learning_companion.tools.execution.contracts import BaseToolHandler


class HandlerRegistry:
    """工具 Handler 注册业务适配层，底层复用基础设施通用 Registry。"""


    def __init__(self):
        self._registry: Registry[str, BaseToolHandler] = Registry(
            base_class=BaseToolHandler,
            package=handlers,
            key_getter=lambda cls: cls.handler_key,
        )

    def get(self, handler_key: str) -> BaseToolHandler | None:
        if not self._registry.supports(handler_key):
            return None
        return self._registry.get(handler_key)

    def contains(self, handler_key: str) -> bool:
        return self._registry.supports(handler_key)

    def list_keys(self) -> tuple[str, ...]:
        return self._registry.keys
