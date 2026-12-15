from fastapi import FastAPI
from opentelemetry import trace
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider

from learning_companion.infrastructure.config import TraceSettings

class Tracing:

    @staticmethod
    def setup_tracing(app: FastAPI, settings: TraceSettings) -> TracerProvider | None:
        """
        初始化OpenTelemetry,并为FastAPI介入自动追踪
        :param app: FastAPI 应用实例
        :param settings: 分布式追踪配置
        :return: TracerProvider | None 创建的追踪提供者，如果追踪功能未启用，则返回None
        """
        # 根据配置决定是否启用分布式追踪
        if not settings.enabled:
            return None
        # 创建Resource用于描述当前服务的身份信息，service.name是OpenTelemetry约定的标准资源属性
        resource = Resource.create(
            {
                "service.name":settings.service_name
            }
        )
        # 创建TracerProvider，TracerProvider是OpenTelemetry SDK中负责创建和管理Span的核心组件
        tracer_provider = TracerProvider(resource=resource)
        #注册为全局TracerProvider，后续通过trace.get_tracer()获取的Tracer将使用该Provider
        trace.set_tracer_provider(tracer_provider)
        # 为FasterAPI接入自动埋点，每个HTTP轻轻都会自动创建Server Span
        # 请求处理期间的日志可以通过Loguru Patcher 关联对应的Trace ID
        FastAPIInstrumentor.instrument_app(app, tracer_provider=tracer_provider)
        return tracer_provider

    @staticmethod
    def shutdown_tracing(app:FastAPI, tracer_provider:TracerProvider|None) -> None:
        """
        清理 OpenTelemetry 追踪资源。
        :param app:FastAPI 应用实例。
        :param tracer_provider:初始化阶段创建的追踪提供者。
        :return:
        """
        # 未启用追踪时，无需执行清理。
        if tracer_provider is None:
            return

        # 移除 FastAPI 自动埋点，避免应用关闭后继续拦截请求。
        FastAPIInstrumentor.uninstrument_app(app)

        # 关闭 TracerProvider，释放其管理的资源。
        tracer_provider.shutdown()
