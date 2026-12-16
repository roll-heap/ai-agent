from typing import Annotated

from fastapi import APIRouter, Depends, Request, HTTPException, status
from psycopg import AsyncConnection, connection, cursor

from learning_companion.api.dependencies import get_database_connection, get_database_pool

database_route = APIRouter()

@database_route.get("/test/database")
async def test_database(connection:Annotated[AsyncConnection, Depends(get_database_connection)]):
    """
    测试数据库连接
    重点关注以下字段：
        字段	                    含义
    pool_size	        当前连接池中的连接总数
    pool_available	    当前可用连接数
    requests_waiting	当前等待连接的请求数
    requests_num	    请求连接的累计次数
    :param request:
    :return:
    """
    # 获取连接
    async with connection.cursor() as cursor:
        await cursor.execute("select 1 as value")
        result = await cursor.fetchone()
    return {"result": result["value"]}

@database_route.get("/health/database")
async def database_health(
        connection:Annotated[AsyncConnection, Depends(get_database_connection)]
):
    """检查数据库健康状态"""
    try:
        async with connection.cursor() as cursor:
            await cursor.execute("select 1")
            await cursor.fetchone()
        return {
            "status":"healthy",
            "database":"available"
        }
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "status": "unhealthy",
                "database": "unavailable"
            }
        ) from e
