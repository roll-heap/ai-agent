"""FastAPI application lifecycle management."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from learning_companion.core.config import get_settings
from learning_companion.core.logging import configure_logging


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Initialize shared infrastructure on startup and release it on shutdown."""

    settings = get_settings()
    configure_logging(settings)
    logger = logging.getLogger("learning_companion")
    logger.info(
        "Application starting: name=%s environment=%s",
        settings.app_name,
        settings.app_env,
    )

    try:
        yield
    finally:
        logger.info("Application shutting down")
