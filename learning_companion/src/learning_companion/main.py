"""FastAPI application entry point."""
import datetime
from contextlib import asynccontextmanager

from fastapi import FastAPI

from learning_companion.infrastructure.config import get_settings


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    manage application lifecycle
    :param app:
    :return:
    """
    # 应用启动：加载配置
    settings = get_settings()
    # 将配置对象保存到FastApi应用状态中,后续业务代码就可以通过应用实例访问它，而不需要每个模块都重新初始化配置
    app.state.settings = settings
    yield
    # 应用关闭：后续在这里释放应用级资源


app = FastAPI(title="AI Learning Companion", lifespan=lifespan)


from loguru import logger

from learning_companion.infrastructure.config import get_settings
from learning_companion.infrastructure.logging import LogRotator

settings = get_settings()
logRouter = LogRotator(1024, datetime)
logRouter.setup_logging(
    settings.logging,
    tracing_enabled=settings.tracing.enabled,
)

logger.debug("Debug log test")
logger.info("Application started")
logger.warning("Warning log test")
logger.error("Error log test")


from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider

# 创建 TracerProvider，并设置为全局追踪提供者。
trace.set_tracer_provider(TracerProvider())

# 获取 Tracer。
tracer = trace.get_tracer(__name__)

# 创建 Span，在 Span 生命周期内输出日志。
with tracer.start_as_current_span("logging-test"):
    logger.info("OpenTelemetry trace test")