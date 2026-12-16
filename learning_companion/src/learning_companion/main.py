"""FastAPI application entry point.

python -m uvicorn learning_companion.main:app --host 127.0.0.1 --port 8000 --reload

"""
from contextlib import asynccontextmanager, AsyncExitStack

import uvicorn
from fastapi import FastAPI
from loguru import logger

from learning_companion.agent.graph import build_tutor_graph
from learning_companion.api.router import api_router
from learning_companion.infrastructure.config import get_settings
from learning_companion.infrastructure.datasource import create_database_engine, create_session_factory
from learning_companion.infrastructure.logging_config import LogRotator
from learning_companion.infrastructure.tracing import Tracing
from learning_companion.llm.factory import create_chat_model


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    manage application lifecycle
    :param app:
    :return:
    """
    # AsyncExitStack，作为 learning_companion 后续统一的资源生命周期管理方式
    # 这里会关闭pgsql连接池，日志tracing_provider，等待lonuru队列中的日志完成写入
    async with AsyncExitStack() as stack:
        # ==================== 应用启动 ====================
        # 加载配置
        settings = get_settings()
        # 将配置对象保存到FastApi应用状态中,后续业务代码就可以通过应用实例访问它，而不需要每个模块都重新初始化配置
        app.state.settings = settings
        # ====== 日志 ======
        # 初始化日志基础组件设施，使用高配置中的文件大小和每日轮转时间创建日志轮转起
        log_rotator = LogRotator(max_size_bytes=settings.logging.rotation_size_bytes, rotation_at=settings.logging.rotation_at)
        log_rotator.setup_logging(settings.logging, tracing_enabled=settings.tracing.enabled)
        # 初始化OpenTelemetry追踪基础设施，为FastAPI自动接入http请求追踪
        tracing_provider = Tracing.setup_tracing(app, settings.tracing)
        # 注册等待日志队列完成写入
        if settings.logging.enqueue:
            stack.push_async_callback(logger.complete)
        # 注册Tracing清理操作
        stack.callback(Tracing.shutdown_tracing, app, tracing_provider)
        # 将TracerProvider保存到应用状态，便于后续访问和管理
        app.state.tracer_provider = tracing_provider

        # ====== 模型 ======
        app.state.chat_model = create_chat_model()
        app.state.tutor_graph = build_tutor_graph(app.state.chat_model)

        # ====== pgsql/SQLAlchemy ======
        # 创建应用级异步数据库引擎
        engine = create_database_engine(settings.pgsql)
        # 创建AsyncSession工厂
        session_factory = create_session_factory(engine)
        # 保存到应用状态，供请求依赖注入使用
        app.state.engine = engine
        app.state.session_factory = session_factory
        # 注册数据库引擎的释放操作
        stack.push_async_callback(engine.dispose)


        logger.info("application started")
        yield
        logger.info("application begin stop")
        # ==================== 应用关闭 ====================
        # await database.close()
        # # 关闭OpenTelemetry,移除FastAPI自动埋点并释放追踪资源
        # Tracing.shutdown_tracing(app, tracing_provider)
        # logger.info("application stopped")
        # # 等待lonuru队列中的日志完成写入
        # if settings.logging.enqueue:
        #     await logger.complete()



app = FastAPI(title="AI Learning Companion", lifespan=lifespan)
app.include_router(router=api_router, prefix="/api")

if __name__=="__main__":
    # 启动后 swagger地址：http://127.0.0.1:8000/docs
    uvicorn.run("learning_companion.main:app", host="127.0.0.1", port=8000, reload=True)