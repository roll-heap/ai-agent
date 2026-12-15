"""
1. 初始化 Loguru。
2. 配置控制台和文件输出。
3. 实现 2 GiB 和每日零点双重轮转。
4. 配置 30 天保留及 gzip 压缩。
5. 支持普通文本和 JSON 格式。
6. 通过 Loguru patcher 注入 OpenTelemetry 的 trace_id、span_id。
"""
import sys
from datetime import datetime

from loguru import logger
from opentelemetry import trace

from learning_companion.infrastructure.config import LoggingSettings


class LogRotator:
    """
    自定义日志轮转器，支持按文件大小和每天指定时间轮转
    """
    def __init__(self, max_size_bytes: int, rotation_at):
        """
         初始化日志轮转器。
        :param max_size_bytes: 日志文件最大容量，单位为字节。
        :param rotation_at: 每天触发时间轮转的时间，例如 00:00:00。
        """
        self.max_size_bytes = max_size_bytes
        self.rotation_at = rotation_at
        # 记录最近一次时间轮转的日期，避免同一天重复触发时间轮转。
        self.last_rotation_date = datetime.now().date()

    def should_rotate(self, message, file) -> bool:
        """
        判断当前日志文件是否需要轮转。
        Loguru 在写入日志之前调用该方法。
        只要文件大小或时间条件任意一个满足，就触发轮转。
        :param message: Loguru 即将写入的日志消息。
        :param file: 当前日志文件对象。
        Returns:
            bool: True 表示需要轮转，False 表示不需要。
        """
        log_time = message.record["time"]
        current_date = log_time.date()

        # 条件一：按时间轮转 日期发生变化，并且当前时间达到配置的轮转时间时触发
        if current_date > self.last_rotation_date:
            if log_time.time() >= self.rotation_at:
                self.last_rotation_date = current_date
                return True
        # 条件二：按文件大小轮转 将文件指针移动到文件末尾，获取当前文件大小
        file.seek(0, 2)
        current_size = file.tell()
        # 计算即写入的日志消息所占用的字节数
        message_size = len(str(message).encode(file.encoding or "utf-8"))
        return current_size + message_size > self.max_size_bytes

    @staticmethod
    def _inject_trace_context(record: dict) -> None:
        """
         将 OpenTelemetry 当前 Span 的追踪信息注入 Loguru 日志记录。
        每条日志在输出前都会执行该方法，从当前执行上下文中获取
        Trace ID 和 Span ID，实现日志与分布式追踪之间的关联。
        :param record:Loguru 内部的日志记录字典。
        :return:
        """
        span_context = trace.get_current_span().get_span_context()
        if span_context.is_valid:
            # Trace Id固定格式化为32位16进制字符串
            record["extra"]["trace_id"] = format(span_context.trace_id, "032x")
            # Span Id固定格式化为16位十六进制字符串
            record["extra"]["span_id"] = format(span_context.span_id, "016x")
        else:
            # 当前没有有效 Span 时使用占位符，不生成虚假的追踪 ID。
            record['extra']["trace_id"] = "-"
            record["extra"]["span_id"] = "-"

    def setup_logging(self, settings: LoggingSettings, tracing_enabled:bool=True) -> None:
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
        if tracing_enabled:
            # 启用追踪时，从当前OpenTelemetry Span注入Trace ID和Span Id
            logger.configure(patcher=self._inject_trace_context)
        else:
            # 未启用追踪时，扔保留两个字段，保证日志结构一致
            logger.configure(
                patcher=lambda record: record["extra"].update(
                    trace_id="-",
                    span_id="-"
                )
            )

        # 定义普通文本日志格式，包含时间，级别，trace id,span id，代码位置和日志消息
        log_format = (
            "{time:YYYY-MM-DD HH:mm:ss.SSS} | "
            "{level: <8} | "
            "TID: {extra[trace_id]} | "
            "span_id: {extra[span_id]} | "
            "{name}:{function}:{line} - {message}"
        )
        # 创建自定义轮转器。
        # 同时支持文件大小达到阈值和每天指定时间触发轮转。
        rotator = LogRotator(
            max_size_bytes=settings.rotation_size_bytes,
            rotation_at=settings.rotation_at,
        )
        # 注册控制台日志处理器。
        logger.add(
            sys.stderr,
            level=settings.level,
            format=log_format,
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
            format=log_format,
            # 根据配置决定输出普通文本或 JSON。
            serialize=settings.output_format == "json",
            # 使用自定义回调判断是否触发日志轮转。
            rotation=rotator.should_rotate,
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
