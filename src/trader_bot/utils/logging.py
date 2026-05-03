"""Structured logging configuration based on loguru.

Phase 1 keeps things simple: stderr sink with level driven by ``LOG_LEVEL``
environment variable. Phase 5 will add JSON file rotation and per-event
audit trails.
"""

from __future__ import annotations

import os
import sys

from loguru import logger

_CONFIGURED = False


def configure_logging(level: str | None = None) -> None:
    """Configure loguru once. Idempotent (safe to call multiple times).

    Args:
        level: Override log level. If ``None``, reads ``LOG_LEVEL`` env var
            (default ``"INFO"``).
    """
    global _CONFIGURED
    if _CONFIGURED:
        return

    effective = (level or os.getenv("LOG_LEVEL") or "INFO").upper()
    logger.remove()
    logger.add(
        sys.stderr,
        level=effective,
        format=(
            "<green>{time:YYYY-MM-DD HH:mm:ss}</green> "
            "| <level>{level: <8}</level> "
            "| <cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> "
            "- <level>{message}</level>"
        ),
        backtrace=False,
        diagnose=False,
    )
    _CONFIGURED = True


__all__ = ["configure_logging", "logger"]
