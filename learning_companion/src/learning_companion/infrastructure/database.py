import pytest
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
        kwargs={
            "autocommit":True,
            "row_factory":dict_row,
            "prepare_threshold":0
        },
        open=False
    )



import asyncio

from learning_companion.infrastructure.config import get_settings


@pytest.mark.asyncio
async def test_database_pool():
    settings = get_settings()

    pool = create_database_pool(settings.pgsql)

    try:
        # 打开连接池，并等待初始连接建立
        await pool.open(wait=True)

        # 从连接池获取连接
        async with pool.connection() as conn:
            async with conn.cursor() as cursor:
                await cursor.execute(
                    """
                    SELECT
                        current_database() AS database,
                        current_user AS username,
                        inet_server_addr() AS host,
                        inet_server_port() AS port
                    """
                )

                result = await cursor.fetchone()
                print(result)

        print("数据库连接池验证通过")

    finally:
        # 关闭连接池
        await pool.close()


if __name__ == "__main__":
    asyncio.run(test_database_pool())

