from typing import AsyncGenerator

from fastapi import Request
from psycopg import AsyncConnection
from psycopg_pool import AsyncConnectionPool


def get_database_pool(request: Request) -> AsyncConnectionPool:
    """
    获取应用级PostgreSQL连接池
    :param request:
    :return:
    """
    return request.app.state.database

async def get_database_connection(request: Request) -> AsyncGenerator[AsyncConnection, None]:
    """
    获取数据库连接，并在请求结束后归还连接池
    :param request:
    :return:
    """
    pool = get_database_pool(request)
    async with pool.connection() as connection:
        yield connection