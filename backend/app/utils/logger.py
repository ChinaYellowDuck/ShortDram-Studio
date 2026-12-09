"""统一日志配置（loguru 门面）。"""

from __future__ import annotations

import sys

from loguru import logger

from app.config import settings

_CONFIGURED = False


def setup_logging() -> None:
    """初始化日志格式与级别，重复调用幂等。"""
    global _CONFIGURED
    if _CONFIGURED:
        return
    logger.remove()
    logger.add(
        sys.stderr,
        level=settings.log_level.upper(),
        format=(
            "<green>{time:YYYY-MM-DD HH:mm:ss}</green> | "
            "<level>{level: <8}</level> | "
            "<cyan>{name}</cyan>:<cyan>{line}</cyan> - <level>{message}</level>"
        ),
        backtrace=settings.debug,
        diagnose=settings.debug,
    )
    _CONFIGURED = True


__all__ = ["logger", "setup_logging"]
