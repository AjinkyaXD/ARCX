"""
utils/logger.py — Central logging configuration.

Call setup_logging() once at application start.  All modules use
logging.getLogger(__name__) so they inherit this config automatically.
"""

import logging
import sys
from pathlib import Path


def setup_logging(
    level: int = logging.INFO,
    log_file: str | None = "assistant.log",
) -> None:
    """Configure root logger with console + optional file handler."""
    handlers: list[logging.Handler] = [
        _console_handler(level),
    ]
    if log_file:
        handlers.append(_file_handler(log_file, level))

    logging.basicConfig(
        level=level,
        handlers=handlers,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )


def _console_handler(level: int) -> logging.StreamHandler:
    handler = logging.StreamHandler(sys.stdout)
    handler.setLevel(logging.WARNING)  # keep console quiet; INFO goes to file
    handler.setFormatter(
        logging.Formatter("[%(levelname)s] %(name)s: %(message)s")
    )
    return handler


def _file_handler(path: str, level: int) -> logging.FileHandler:
    handler = logging.FileHandler(path, encoding="utf-8")
    handler.setLevel(level)
    handler.setFormatter(
        logging.Formatter(
            "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
    )
    return handler
