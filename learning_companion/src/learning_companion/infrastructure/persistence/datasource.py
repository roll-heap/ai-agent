from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from psycopg.conninfo import make_conninfo
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool
from sqlalchemy.engine import URL
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine, async_sessionmaker, AsyncSession

from learning_companion.infrastructure.config import PgSqlSettings


def create_database_engine(settings: PgSqlSettings) -> AsyncEngine:
    """创建PostgreSQL 异步数据库引擎"""
    database_url = URL.create(
        drivername="postgresql+psycopg",
        username=settings.user.get_secret_value(),
        password=settings.password.get_secret_value(),
        host=settings.host,
        port=settings.port,
        database=settings.database,
    )
    return create_async_engine(
        database_url,
        pool_size=settings.pool_alchemy_size,
        max_overflow=0, # 默认连接池允许额外创建溢出连接, 让连接池最大连接数保持在 pool_size，避免超出原来设定的最大连接数。
        pool_timeout=settings.pool_timeout,
        pool_pre_ping=True, # 连接池的连接有效性检查机制。
        echo=False,
    )

def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """创建异步Session工厂"""
    return async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False
    )

def create_checkpointer_pool(settings: PgSqlSettings) -> AsyncConnectionPool:
    """
    创建 LangGraph Checkpointer 专用的 PostgreSQL 异步连接池。
    :param settings:
    :return:
    """
    conninfo = make_conninfo(
        host=settings.host,
        port=settings.port,
        dbname=settings.database,
        user=settings.user.get_secret_value(),
        password=settings.password.get_secret_value(),
    )

    return AsyncConnectionPool(
        conninfo=conninfo,
        min_size=settings.pool_min_size,
        max_size=settings.pool_max_size,
        kwargs={
            "autocommit": True,
            "prepare_threshold": 0,
            "row_factory": dict_row,
        },
        # 检查无效的连接
        check=AsyncConnectionPool.check_connection,
        open=False,
    )

def create_checkpointer(pool: AsyncConnectionPool,) -> AsyncPostgresSaver:
    """创建 LangGraph PostgreSQL checkpointer。"""
    return AsyncPostgresSaver(pool)