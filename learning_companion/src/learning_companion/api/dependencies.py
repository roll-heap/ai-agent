from typing import AsyncGenerator

from fastapi import Request
from loguru import logger
from psycopg import AsyncConnection
from psycopg_pool import AsyncConnectionPool


def get_database_pool(request: Request) -> AsyncConnectionPool:
    """
    获取应用级PostgreSQL连接池
    :param request:
    :return:
    """
    return request.app.state.datasource

async def get_database_connection(request: Request) -> AsyncGenerator[AsyncConnection, None]:
    """
    获取数据库连接，并在请求结束后归还连接池
    :param request:
    :return:
    """
    pool = get_database_pool(request)
    logger.info(f"获取连接前:{pool.get_stats()}")
    try:
        async with pool.connection() as connection:
            logger.info(f"获取连接:{pool.get_stats()}")
            yield connection
    finally:
        logger.info(f"获取连接后:{pool.get_stats()}")
