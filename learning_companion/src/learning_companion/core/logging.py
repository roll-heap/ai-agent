"""Application logging configuration."""

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

from learning_companion.core.config import Settings


def configure_logging(settings: Settings) -> None:
    """Configure console and rotating-file handlers for the application."""

    log_level = getattr(logging, settings.log_level.upper(), None)
    if not isinstance(log_level, int):
        raise ValueError(f"Invalid log level: {settings.log_level}")

    log_directory = Path(settings.log_dir)
    log_directory.mkdir(parents=True, exist_ok=True)

    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)

    file_handler = RotatingFileHandler(
        log_directory / settings.log_file,
        maxBytes=settings.log_max_bytes,
        backupCount=settings.log_backup_count,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)

    app_logger = logging.getLogger("learning_companion")
    app_logger.setLevel(log_level)
    app_logger.propagate = False

    for handler in app_logger.handlers[:]:
        app_logger.removeHandler(handler)
        handler.close()

    app_logger.addHandler(console_handler)
    app_logger.addHandler(file_handler)
