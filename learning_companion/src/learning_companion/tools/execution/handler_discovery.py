from learning_companion.infrastructure.registry.class_scanner import ClassScanner
from learning_companion.tools import handlers
from learning_companion.tools.execution.contracts import ToolHandler
from learning_companion.tools.execution.exceptions import ToolHandlerRegistrationError
from learning_companion.tools.execution.handler_registry import HandlerRegistry


class HandlerDiscovery:
    """在应用启动时发现并注册固定 Handler 包中的实现类。"""

    @classmethod
    def create_registry(cls) -> HandlerRegistry:
        registry = HandlerRegistry()
        handler_classes = ClassScanner.scan(
            base_class=ToolHandler,
            package=handlers,
            recursive=True,
        )

        for handler_class in handler_classes:
            handler_key = getattr(handler_class, "handler_key", None)
            if not isinstance(handler_key, str) or not handler_key:
                raise ToolHandlerRegistrationError(
                    f"Handler 未声明有效的 handler_key：{handler_class.__module__}.{handler_class.__qualname__}"
                )

            try:
                handler = handler_class()
            except Exception as exc:
                raise ToolHandlerRegistrationError(
                    f"Handler 实例化失败：{handler_key}"
                ) from exc

            registry.register(handler_key, handler)

        return registry
