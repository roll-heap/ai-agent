from typing import Annotated

from fastapi import APIRouter, Depends,Request
from psycopg import AsyncConnection, connection, cursor

from learning_companion.api.dependencies import get_database_connection

database_route = APIRouter()

@database_route.get("/test/database")
async def test_database(request:Request):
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
    datasource = request.app.state.datasource
    print("获取连接前：", datasource.get_stats())
    # 获取连接
    async with datasource.connection() as conn:
        async with conn.cursor() as cursor:
            print("获取连接后：", datasource.get_stats())
            await cursor.execute("SELECT 1 AS value")
            result = await cursor.fetchone()
    print("归还连接后：", datasource.get_stats())
    return {"result": result["value"]}