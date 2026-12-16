from psycopg.conninfo import make_conninfo
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from learning_companion.infrastructure.config import PgSqlSettings


def create_database_pool(settings: PgSqlSettings) -> AsyncConnectionPool:
    """创建PostgreSQL异步连接池"""
    #使用make_conninfo构建连接字符串，避免用户名。密码中的特殊字符坡缓连接字符串
    conninfo = make_conninfo(
        host=settings.host,
        port=settings.port,
        dbname=settings.database,
        user=settings.user.get_secret_value(),
        password=settings.password.get_secret_value()
    )
    return AsyncConnectionPool(
        conninfo=conninfo,
        min_size=settings.pool_min_size,
        max_size=settings.pool_max_size,
        timeout=settings.pool_timeout,
        check=AsyncConnectionPool.check_connection,
        kwargs={
            "autocommit":True,
            "row_factory":dict_row,
            "prepare_threshold":0
        },
        open=False
    )