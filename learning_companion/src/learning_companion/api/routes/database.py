from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text

from learning_companion.api.dependencies import get_database_session

database_route = APIRouter()

@database_route.get("/test/database")
async def test_database(
    session:Annotated[AsyncSession, Depends(get_database_session)]
):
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
    result = await session.execute(text("select 1 as value"))
    value = result.scalar_one() # 获取唯一一行的第一列。如果没有结果或结果不唯一，会抛出异常。
    return {"result":value}

@database_route.get("/health/database")
async def database_health(
        session:Annotated[AsyncSession, Depends(get_database_session)]
):
    """检查数据库健康状态"""
    try:
        await session.execute(text("select 1"))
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
