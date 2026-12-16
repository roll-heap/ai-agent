from typing import AsyncGenerator

from fastapi import Request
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
    获取请求级数据库Session,并在请求结束后关闭
    :param request:
    :return:
    """
    session_factory = get_session_factory(request)
    async with session_factory() as session:
        yield session