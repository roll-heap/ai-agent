"""FastAPI application entry point."""

from fastapi import FastAPI

from learning_companion.core.config import get_settings
from learning_companion.core.lifespan import lifespan

settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    lifespan=lifespan,
)
