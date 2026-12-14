"""FastAPI application entry point."""
from contextlib import asynccontextmanager

from fastapi import FastAPI

from learning_companion.infrastructure.config import get_settings


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    manage application lifecycle
    :param app:
    :return:
    """
    # 应用启动：加载配置
    settings = get_settings()
    # 将配置对象保存到FastApi应用状态中,后续业务代码就可以通过应用实例访问它，而不需要每个模块都重新初始化配置
    app.state.settings = settings
    yield
    # 应用关闭：后续在这里释放应用级资源


app = FastAPI(title="AI Learning Companion", lifespan=lifespan)
