"""
utils/logger.py — Centralised logging setup.

Call setup_logging() once at startup. All other modules do:
    import logging
    logger = logging.getLogger(__name__)
"""

from __future__ import annotations
import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path


def setup_logging(
    level: str = "INFO",
    log_to_file: bool = True,
    log_file: Path | None = None,
    max_bytes: int = 1_000_000,
    backup_count: int = 3,
) -> None:
    """Configure the root logger. Safe to call multiple times."""
    numeric = getattr(logging, level.upper(), logging.INFO)
    fmt = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
    datefmt = "%H:%M:%S"

    handlers: list[logging.Handler] = [_console_handler()]

    if log_to_file and log_file:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        handlers.append(_file_handler(log_file, numeric, max_bytes, backup_count))

    logging.basicConfig(level=numeric, handlers=handlers, format=fmt, datefmt=datefmt)


def _console_handler() -> logging.StreamHandler:
    h = logging.StreamHandler(sys.stdout)
    h.setLevel(logging.WARNING)   # console stays quiet; details go to file
    h.setFormatter(logging.Formatter("[%(levelname)s] %(name)s: %(message)s"))
    return h


def _file_handler(path: Path, level: int, max_bytes: int, backup_count: int) -> RotatingFileHandler:
    h = RotatingFileHandler(path, maxBytes=max_bytes, backupCount=backup_count, encoding="utf-8")
    h.setLevel(level)
    h.setFormatter(logging.Formatter(
        "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    ))
    return h
