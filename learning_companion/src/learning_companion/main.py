"""FastAPI application entry point.

python -m uvicorn learning_companion.main:app --host 127.0.0.1 --port 8000 --reload

"""
from contextlib import asynccontextmanager, AsyncExitStack

import uvicorn
from fastapi import FastAPI
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from loguru import logger

from learning_companion.agent.graph import build_tutor_graph
from learning_companion.api.router import api_router
from learning_companion.infrastructure.config import get_settings, Settings, PgSqlSettings, OSSSettings
from learning_companion.infrastructure.document_processing.docling_parser import DoclingDocumentParser
from learning_companion.infrastructure.document_processing.semantic_chunker import SemanticDocumentChunker
from learning_companion.infrastructure.logging_config import LogConfig
from learning_companion.infrastructure.persistence.datasource import create_database_engine, create_session_factory, \
    create_checkpointer_pool, create_checkpointer
from learning_companion.infrastructure.storage.aliyun_oss_storage import create_oss_client, AliyunOSSFileStorage
from learning_companion.infrastructure.tracing import Tracing
from learning_companion.llm.embedding_adapter import LangChainEmbeddingAdapter
from learning_companion.llm.embedding_factory import create_embeddings
from learning_companion.llm.factory import create_chat_model
from learning_companion.tools.dispatch.tool_dispatcher import ToolDispatcher
from learning_companion.tools.execution import ToolSchemaValidator, InternalToolExecutor, \
    HandlerRegistry
from learning_companion.tools.search.tool_search import ToolSearch
from learning_companion.tools.tool_adapter import create_model_tools

async def init_log(settings:Settings, stack:AsyncExitStack):
    """
    初始化日志
    :param settings:
    :param stack:
    :return:
    """
    # 初始化日志基础组件设施，使用高配置中的文件大小和每日轮转时间创建日志轮转起
    LogConfig.init_logging(settings.logging)
    # 初始化OpenTelemetry追踪基础设施，为FastAPI自动接入http请求追踪
    tracing_provider = Tracing.setup_tracing(app, settings.tracing)
    # 注册等待日志队列完成写入
    if settings.logging.enqueue:
        stack.push_async_callback(logger.complete)
    # 注册Tracing清理操作
    stack.callback(Tracing.shutdown_tracing, app, tracing_provider)
    # 将TracerProvider保存到应用状态，便于后续访问和管理
    app.state.tracer_provider = tracing_provider

async def init_sql_alchemy(pgsql_settings: PgSqlSettings, stack:AsyncExitStack):
    """
    初始化：pgsql/SQLAlchemy
    :param pgsql_settings:
    :param stack:
    :return:
    """
    # 创建应用级异步数据库引擎
    engine = create_database_engine(pgsql_settings)
    # 创建AsyncSession工厂
    session_factory = create_session_factory(engine)
    # 保存到应用状态，供请求依赖注入使用
    app.state.engine = engine
    app.state.session_factory = session_factory
    # 注册数据库引擎的释放操作
    stack.push_async_callback(engine.dispose)

async def init_checkpointer(pgsql_settings: PgSqlSettings, stack:AsyncExitStack) -> AsyncPostgresSaver:
    # ================== LangGraph checkpointer ==================
    # 创建 checkpointer 专用连接池
    checkpointer_pool = create_checkpointer_pool(pgsql_settings)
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
    return checkpointer

async def init_OSS(oss:OSSSettings, stack:AsyncExitStack):
    """
    阿里云OSS
    :param oss:
    :param stack:
    :return:
    """
    if oss.enabled:
        oss_client = create_oss_client(oss)
        # 注册应用关闭时释放 OSS 客户端。
        stack.push_async_callback(oss_client.close)
        app.state.file_storage = AliyunOSSFileStorage(client=oss_client, settings=oss)

async def init_embedding(settings:Settings):
    # ================== Embeddings ==================
    # 创建 LangChain Embeddings 实例。
    embeddings = create_embeddings(settings.embedding)
    # 适配成 LlamaIndex BaseEmbedding。
    embedding_adapter = LangChainEmbeddingAdapter(embeddings=embeddings, model_name=settings.embedding.model_name)
    # 创建 Docling 解析器。
    # 同一个应用生命周期内复用。
    document_parser = DoclingDocumentParser()
    # 创建语义切分器。
    document_chunker = SemanticDocumentChunker(
        embedding_adapter=embedding_adapter,
        breakpoint_percentile_threshold=settings.knowledge_processing.breakpoint_percentile_threshold,
        buffer_size=settings.knowledge_processing.buffer_size,
        chunk_size=settings.knowledge_processing.chunk_size,
        chunk_overlap=settings.knowledge_processing.chunk_overlap,
    )
    # 注册到 app.state，供依赖注入使用。
    app.state.embeddings = embeddings
    app.state.embedding_adapter = embedding_adapter
    app.state.document_parser = document_parser
    app.state.document_chunker = document_chunker

async def init_tool() -> tuple:
    # ================== 工具渐进式披露基础设施 ==================
    # 应用级Handler Registry
    handler_registry = HandlerRegistry()
    # 应用级schema Validator
    schema_validator = ToolSchemaValidator()
    # 应用级Internal Tool Executor
    internal_tool_executor = InternalToolExecutor(registry=handler_registry, schema_validator=schema_validator)
    # 应用级Tool Search,不持有请求级ToolCatalog/AsyncSession
    tool_search = ToolSearch()
    # 应用级Tool Dispatcher，不持有请求级ToolCatalog/AsyncSession
    tool_dispatcher = ToolDispatcher(internal_executor=internal_tool_executor)

    app.state.handler_registry = handler_registry
    app.state.schema_validator = schema_validator
    app.state.internal_tool_executor = internal_tool_executor
    app.state.tool_search = tool_search
    app.state.tool_dispatcher = tool_dispatcher
    # 创建固定模型工具
    return create_model_tools(tool_search=tool_search, tool_dispatcher=tool_dispatcher)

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

        await init_log(settings, stack)
        await init_sql_alchemy(settings.pgsql, stack)
        checkpointer = await init_checkpointer(settings.pgsql, stack)
        await init_OSS(settings.oss, stack)
        await init_embedding(settings)
        # ================== 创建模型 ==================
        app.state.chat_model = create_chat_model()
        model_tools = await init_tool()
        # ================== graph ==================
        app.state.tutor_graph = build_tutor_graph(app.state.chat_model, checkpointer, model_tools)
        logger.info("application started")
        yield
        logger.info("application begin stop")



app = FastAPI(title="AI Learning Companion", lifespan=lifespan)
app.include_router(router=api_router, prefix="/api")

if __name__=="__main__":
    # 启动后 swagger地址：http://127.0.0.1:8000/docs
    uvicorn.run("learning_companion.main:app", host="127.0.0.1", port=8000, reload=True)