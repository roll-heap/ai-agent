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
from learning_companion.infrastructure.persistence.datasource import create_database_engine, create_session_factory, \
    create_checkpointer_pool, create_checkpointer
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

        # ====== LangGraph checkpointer ======
        # 创建 checkpointer 专用连接池
        checkpointer_pool = create_checkpointer_pool(settings=settings.pgsql)
        # 打开连接池
        await checkpointer_pool.open()
        # 立即注册清理操作，确保后续初始化失败也能关闭连接池
        stack.push_async_callback(checkpointer_pool.close)
        # 等待连接池完成初始化
        await checkpointer_pool.wait()
        # 创建 checkpointer
        checkpointer = create_checkpointer(checkpointer_pool)
        # 初始化 checkpointer 自己管理的数据库表
        await checkpointer.setup()
        # 保存到应用状态
        app.state.checkpointer_pool = checkpointer_pool
        app.state.checkpointer = checkpointer

        # ====== 模型 ======
        app.state.chat_model = create_chat_model()
        app.state.tutor_graph = build_tutor_graph(app.state.chat_model, checkpointer)

        logger.info("application started")
        yield
        logger.info("application begin stop")



app = FastAPI(title="AI Learning Companion", lifespan=lifespan)
app.include_router(router=api_router, prefix="/api")

if __name__=="__main__":
    # 启动后 swagger地址：http://127.0.0.1:8000/docs
    uvicorn.run("learning_companion.main:app", host="127.0.0.1", port=8000, reload=True)