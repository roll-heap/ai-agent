"""FastAPI application entry point.

python -m uvicorn learning_companion.main:app --host 127.0.0.1 --port 8000 --reload

"""
import uvicorn
from contextlib import asynccontextmanager, AsyncExitStack
from fastapi import FastAPI
from loguru import logger

from learning_companion.api.router import api_router
from learning_companion.infrastructure.lifecycle import ApplicationLifecycle


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    manage application lifecycle
    :param app:
    :return:
    """
    life_cycle = ApplicationLifecycle(app)
    async with AsyncExitStack() as stack:
        await life_cycle.lifespan(stack)
        logger.info("application started")
        yield
        logger.info("application begin stop")



app = FastAPI(title="AI Learning Companion", lifespan=lifespan)
app.include_router(router=api_router, prefix="/api")

if __name__=="__main__":
    # 启动后 swagger地址：http://127.0.0.1:8000/docs
    uvicorn.run("learning_companion.main:app", host="127.0.0.1", port=8000, reload=True)