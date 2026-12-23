from typing import Any

from jsonschema import FormatChecker, Draft202012Validator, SchemaError

from learning_companion.tools.execution.exceptions import ToolSchemaConfigurationError, ToolParameterValidationError


class ToolSchemaValidator:
    """
    基于数据库Json Schema校验工具参数
    这里使用 Draft 2020-12，与现有 009_seed_builtin_tools.sql 一致
    """
    MAX_ERRORS = 10

    def __init__(self):
        self.format_checker = FormatChecker()

    def validate(self, schema: dict[str, Any], arguments:dict[str, Any]) -> dict[str, Any]:
        if not isinstance(schema, dict):
            raise ToolSchemaConfigurationError("工具 input_schema 必须是 JSON 对象")
        if schema.get("type") != "object":
            raise ToolSchemaConfigurationError("工具 input_schema 根节点必须声明 type=object")
        try:
            Draft202012Validator.check_schema(schema)
        except SchemaError as exc:
            raise ToolSchemaConfigurationError(f"工具 JSON Schema 配置错误：{exc.message}") from exc
        if not isinstance(arguments, dict):
            raise ToolParameterValidationError(["arguments 必须是 JSON 对象"])
        validator = Draft202012Validator(schema, format_checker=self.format_checker)
        errors = sorted(
            validator.iter_errors(arguments),
            key=lambda error: list(error.absolute_path),
        )
        if errors:
            messages = [self._format_error(error) for error in errors[:self.MAX_ERRORS]]
            raise ToolParameterValidationError(messages)

        return arguments

    @staticmethod
    def _format_error(error) -> str:
        path = "$"
        for item in error.absolute_path:
            if isinstance(item, int):
                path += f"[{item}]"
            else:
                path += f".{item}"
        return f"{path}: {error.message}"
