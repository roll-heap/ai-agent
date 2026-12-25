class ToolExecutionError(Exception):
    """工具执行基础异常。"""


class ToolHandlerNotFoundError(ToolExecutionError):
    """没有找到对应的 Handler。"""


class ToolHandlerRegistrationError(ToolExecutionError):
    """Handler 注册异常。"""


class ToolParameterValidationError(ToolExecutionError):
    """工具参数校验失败。"""

    def __init__(self, errors: list[str]):
        self.errors = errors
        super().__init__("工具参数校验失败：" + "; ".join(errors))


class ToolSchemaConfigurationError(ToolExecutionError):
    """数据库中的 JSON Schema 配置异常。"""


class ToolExecutionTimeoutError(ToolExecutionError):
    """工具执行超时。"""


class ToolNotAvailableError(ToolExecutionError):
    """工具不可用。"""


class ToolNotDisclosedError(ToolExecutionError):
    """工具尚未向模型披露。"""


class ToolVersionMismatchError(ToolExecutionError):
    """工具定义版本已发生变化。"""


class ToolPermissionDeniedError(ToolExecutionError):
    """没有工具执行权限。"""