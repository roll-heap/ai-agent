"""FastAPI application entry point.

python -m uvicorn learn_partner.main:app --host 127.0.0.1 --port 8000 --reload
"""
import uvicorn
from contextlib import asynccontextmanager, AsyncExitStack

from fastapi import FastAPI
from loguru import logger

from learn_partner.api.middleware import RequestBodySizeLimitMiddleware
from learn_partner.api.router import api_router
from learn_partner.infrastructure.lifecycle import ApplicationLifecycle


@asynccontextmanager
async def lifespan(app: FastAPI):
    life_cycle = ApplicationLifecycle(app)
    async with AsyncExitStack() as stack:
        await life_cycle.lifespan(stack)
        logger.info("application started")
        yield
        logger.info("application begin stop")


app = FastAPI(title="AI Learning Partner", lifespan=lifespan)
app.add_middleware(RequestBodySizeLimitMiddleware)
app.include_router(router=api_router, prefix="/api")


if __name__ == "__main__":
    uvicorn.run(
        "learn_partner.main:app",
        host="127.0.0.1",
        port=8000,
        reload=True,
    )
