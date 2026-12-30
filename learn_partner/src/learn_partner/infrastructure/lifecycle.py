from contextlib import AsyncExitStack
from fastapi import FastAPI
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from loguru import logger

from learn_partner.agent.graph import build_tutor_graph
from learn_partner.infrastructure.config import get_settings, PgSqlSettings
from learn_partner.infrastructure.logging_config import LogConfig
from learn_partner.infrastructure.persistence.datasource import create_database_engine, create_session_factory, \
    create_checkpointer_pool, create_checkpointer
from learn_partner.infrastructure.storage.aliyun_oss_storage import create_oss_client, AliyunOSSFileStorage
from learn_partner.infrastructure.tracing import Tracing
from learn_partner.llm.model_factory import create_chat_model
from learn_partner.tools.dispatch.tool_dispatcher import ToolDispatcher
from learn_partner.tools.execution import HandlerRegistry, ToolSchemaValidator, InternalToolExecutor
from learn_partner.tools.search.tool_search import ToolSearch
from learn_partner.tools.tool_adapter import create_model_tools


class ApplicationLifecycle:

    def __init__(self, app: FastAPI):
        self.app = app

    async def lifespan(self, stack:AsyncExitStack):
        settings = get_settings()
        self.app.state.settings = settings

        self._init_log(settings, stack)
        self._init_sqlalchemy(settings.pgsql, stack)
        await self._init_checkpointer(settings.pgsql, stack)
        # 初始化 OSS 文件存储。
        await self._init_oss(settings.oss, stack)
        self.app.state.chat_model = create_chat_model(settings.model)
        model_tools = self._init_tool()
        self.app.state.tutor_graph = build_tutor_graph(self.app.state.chat_model, self.app.state.checkpointer, model_tools)


    def _init_log(self, settings, stack):
        """
        初始化日志
        :param settings:
        :param stack:
        :return:
        """
        # 初始化日志基础组件设施，使用高配置中的文件大小和每日轮转时间创建日志轮转起
        LogConfig.init_logging(settings.logging)
        # 初始化OpenTelemetry追踪基础设施，为FastAPI自动接入http请求追踪
        tracing_provider = Tracing.setup_tracing(self.app, settings.tracing)
        # 注册等待日志队列完成写入`
        if settings.logging.enqueue:
            stack.push_async_callback(logger.complete)
        # 注册Tracing清理操作
        stack.callback(Tracing.shutdown_tracing, self.app, tracing_provider)
        # 将TracerProvider保存到应用状态，便于后续访问和管理
        self.app.state.tracer_provider = tracing_provider

    def _init_sqlalchemy(self, pgsql_settings:PgSqlSettings, stack):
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
        self.app.state.engine = engine
        self.app.state.session_factory = session_factory
        # 注册数据库引擎的释放操作
        stack.push_async_callback(engine.dispose)

    async def _init_checkpointer(self, pgsql_settings: PgSqlSettings, stack) -> AsyncPostgresSaver:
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
        self.app.state.checkpointer_pool = checkpointer_pool
        self.app.state.checkpointer = checkpointer
        return checkpointer

    async def _init_oss(self, oss_settings, stack):
        """
        初始化 OSS 文件存储。

        OSS Client 是应用级资源：
        - 整个 FastAPI 应用共享一个 Client。
        - 不在每个 HTTP 请求中重复创建 Client。
        - 应用关闭时统一释放 Client。
        """
        # 未启用 OSS 时，不创建客户端。
        if not oss_settings.enabled:
            self.app.state.file_storage = None
            return
        # 创建阿里云 OSS 异步客户端。
        client = create_oss_client(
            region=oss_settings.region,
            endpoint=oss_settings.endpoint,
            connect_timeout=oss_settings.connect_timeout,
            readwrite_timeout=oss_settings.readwrite_timeout,
            retry_max_attempts=oss_settings.retry_max_attempts,
        )
        # 立即注册释放操作。
        # 即使后续应用初始化失败，AsyncExitStack 也会关闭 Client。
        stack.push_async_callback(client.close)
        # 创建统一文件存储实现。
        file_storage = AliyunOSSFileStorage(
            client=client,
            bucket=oss_settings.bucket,
            storage_prefix=oss_settings.storage_prefix,
            max_upload_size_bytes=oss_settings.max_upload_size_bytes,
            download_url_expiry_seconds=oss_settings.download_url_expiry_seconds,
        )
        # 保存到应用状态，供后续依赖注入使用。
        self.app.state.oss_client = client
        self.app.state.file_storage = file_storage


    def _init_tool(self) -> tuple:
        """
        工具渐进式披露基础设施
        :return:
        """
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

        self.app.state.handler_registry = handler_registry
        self.app.state.schema_validator = schema_validator
        self.app.state.internal_tool_executor = internal_tool_executor
        self.app.state.tool_search = tool_search
        self.app.state.tool_dispatcher = tool_dispatcher
        # 创建固定模型工具
        return create_model_tools(tool_search=tool_search, tool_dispatcher=tool_dispatcher)