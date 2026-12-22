"""
1. 初始化 Loguru。
2. 配置控制台和文件输出。
3. 实现 2 GiB 和每日零点双重轮转。
4. 配置 30 天保留及 gzip 压缩。
5. 支持普通文本和 JSON 格式。
6. 通过 Loguru patcher 注入 OpenTelemetry 的 trace_id、span_id。
"""
import sys
from datetime import datetime, date, time
from decimal import Decimal
from enum import Enum
from pathlib import Path
from uuid import UUID

from loguru import logger
from opentelemetry import trace

from learning_companion.infrastructure.config import LoggingSettings

class LogConfig:
    """应用日志配置及统一日志预处理。"""

    # 统一维护敏感字段名称，匹配时不区分大小写
    SENSITIVE_KEYS = {
        "password",
        "passwd",
        "secret",
        "client_secret",
        "private_key",
        "token",
        "access_token",
        "refresh_token",
        "api_key",
        "authorization",
        "cookie",
        "set_cookie",
        "phone",
        "phone_number",
        "mobile",
        "email",
        "email_address",
    }

    @staticmethod
    def _is_sensitive_key(key: object) -> bool:
        """判断字段名是否属于敏感字段。"""
        if not isinstance(key, str):
            return False
        normalized = key.strip().lower().replace("-", "_")
        if normalized in LogConfig.SENSITIVE_KEYS:
            return True
        # 覆盖 access_token、user_password 等组合字段
        suffixes = ("_password", "_passwd", "_secret", "_token", "_api_key")
        return normalized.endswith(suffixes)

    @staticmethod
    def _sanitize_value(value, key: object = None):
        """递归处理结构化数据，不遍历未知对象的内部属性。"""
        # 敏感字段直接整体遮盖
        if LogConfig._is_sensitive_key(key):
            return "******"
        if value is None or isinstance(value, (str, int, float, bool)):
            return value
        if isinstance(value, (UUID, Decimal, datetime, date, time, Path)):
            return str(value)
        if isinstance(value, Enum):
            return LogConfig._sanitize_value(value.value)
        if isinstance(value, dict):
            return {
                item_key: LogConfig._sanitize_value(item_value, item_key)
                for item_key, item_value in value.items()
            }
        if isinstance(value, (list, tuple, set)):
            return [
                LogConfig._sanitize_value(item)
                for item in value
            ]
        # 不调用 ORM 对象的属性，不触发 SQLAlchemy 懒加载；
        # 其他复杂对象也不擅自展开，避免泄露内部数据。
        return f"<{type(value).__name__}>"

    @staticmethod
    def _patch_record(record: dict) -> None:
        """统一执行日志脱敏和 Trace 上下文注入。"""
        # 1. 递归脱敏所有通过 logger.bind() 传入的结构化数据
        record["extra"] = LogConfig._sanitize_value(record["extra"])
        # 2. 注入 OpenTelemetry Trace 上下文
        span = trace.get_current_span()
        span_context = span.get_span_context()
        if span_context.is_valid:
            record["extra"].update(
                trace_id=f"{span_context.trace_id:032x}",
                span_id=f"{span_context.span_id:016x}",
            )
        else:
            record["extra"].update(trace_id="-", span_id="-",)


    @staticmethod
    def init_logging(settings: LoggingSettings) -> None:
        """
        初始化应用日志系统。
        根据 LoggingSettings 配置控制台和文件日志输出，
        包括日志级别、格式、轮转、保留时间、压缩和异步写入。
        :param settings:应用日志配置
        :param tracing_enabled:是否启用 OpenTelemetry 追踪信息注入
        :return:
        """
        # 确保日志目录存在；目录不存在时自动创建。
        settings.directory.mkdir(parents=True, exist_ok=True)
        # 拼接日志文件完整路径
        log_file = settings.directory / settings.file_name
        # 移除Loguru默认处理器以及之前注册的所有处理器，避免重复初始化时出现重复日志输出
        logger.remove()
        # 配置日志记录器的Patcher，Patcher会在日志记录生成后，日志输出前执行
        # 从当前OpenTelemetry Span注入Trace ID和Span Id
        logger.configure(patcher=LogConfig._patch_record)

        # 定义普通文本日志格式，包含时间，级别，trace id,span id，代码位置和日志消息
        log_format = (
            "{time:YYYY-MM-DD HH:mm:ss.SSS} | "
            "{level: <8} | "
            "TID: {extra[trace_id]} | "
            "span_id: {extra[span_id]} | "
            "{name}:{function}:{line} - {message}"
        )
        def dynamic_formatter(record:dict) -> str:
            """根据日志中的extra字段动态生成文本格式"""
            extra = record["extra"]
            format_string = log_format
            if "service_args" in extra:
                format_string += " | args: {extra[service_args]}"
            if "service_result" in extra:
                format_string += " | result: {extra[service_result]}"
            if "elapsed_seconds" in extra:
                format_string += " | elapsed: {extra[elapsed_seconds]}s"
                # callable formatter 需要显式保留异常信息占位符
            format_string += "\n{exception}"
            return format_string

        # 注册控制台日志处理器。
        logger.add(
            # sys.stderr,# 标准错误输出
            sys.stdout, # 标准输出，包括控制台日志输出
            level=settings.level,
            format=(log_format if settings.output_format=="json" else dynamic_formatter),
            # serialize=True 时输出 JSON 格式；否则使用上面的文本格式。
            serialize=settings.output_format == "json",
            # 启用队列异步写入，降低业务线程直接执行日志 I/O 的开销。
            enqueue=settings.enqueue,
            # 在异常日志中附加调用栈信息。
            backtrace=True,
            # 禁止诊断信息输出，避免意外暴露局部变量等敏感数据。
            diagnose=False,
        )

        # 注册文件日志处理器。
        logger.add(
            str(log_file),
            level=settings.level,
            format=(log_format if settings.output_format=="json" else dynamic_formatter),
            # 根据配置决定输出普通文本或 JSON。
            serialize=settings.output_format == "json",
            # 触发日志轮转,时间和文件大小。
            rotation=[settings.rotation_size_bytes, settings.rotation_at],
            # 保留最近指定天数的日志文件。
            retention=f"{settings.retention_days} days",
            # 轮转后的日志文件使用 gzip 压缩。
            compression=settings.compression,
            # 启用队列异步写入。
            enqueue=settings.enqueue,
            # 异常日志附加调用栈信息。
            backtrace=True,
            # 不输出可能包含敏感数据的局部变量诊断信息。
            diagnose=False,
            # 日志文件统一使用 UTF-8 编码。
            encoding="utf-8",
        )
