from typing import Annotated, AsyncGenerator

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession


def get_session_factory(request: Request):
    """
    获取应用级AsyncSession工厂
    :param request:
    :return:
    """
    return request.app.state.session_factory


async def get_database_session(request: Request) -> AsyncGenerator[AsyncSession, None]:
    """
    获取请求级数据库Session，并统一管理请求事务和Session生命周期。
    请求正常完成时提交，发生异常时回滚。
    :param request:
    :return:
    """
    session_factory = get_session_factory(request)
    async with session_factory() as session:
        async with session.begin():
            yield session


# 在响应发送前结束事务，确保提交失败时不会向客户端返回成功响应。
DatabaseSession = Annotated[
    AsyncSession,
    Depends(get_database_session, scope="function"),
]
