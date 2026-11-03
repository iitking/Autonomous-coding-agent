"""Structured logging setup for the agent with fallback to standard library logging."""
from __future__ import annotations

import logging
import sys
from typing import Any


class _StdlibLoggerWrapper:
    """Fallback wrapper that accepts kwargs for structured logging when structlog is not installed."""

    def __init__(self, logger: logging.Logger) -> None:
        self._logger = logger

    def _fmt(self, msg: str, kwargs: dict[str, Any]) -> str:
        if not kwargs:
            return msg
        kv = " ".join(f"{k}={v}" for k, v in kwargs.items())
        return f"{msg} | {kv}"

    def debug(self, msg: str, *args: Any, **kwargs: Any) -> None:
        self._logger.debug(self._fmt(msg, kwargs), *args)

    def info(self, msg: str, *args: Any, **kwargs: Any) -> None:
        self._logger.info(self._fmt(msg, kwargs), *args)

    def warning(self, msg: str, *args: Any, **kwargs: Any) -> None:
        self._logger.warning(self._fmt(msg, kwargs), *args)

    def error(self, msg: str, *args: Any, **kwargs: Any) -> None:
        self._logger.error(self._fmt(msg, kwargs), *args)

    def critical(self, msg: str, *args: Any, **kwargs: Any) -> None:
        self._logger.critical(self._fmt(msg, kwargs), *args)


def setup_logging(level: str = "INFO") -> None:
    """Configure structured logging."""
    logging.basicConfig(
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        stream=sys.stdout,
        level=getattr(logging, level.upper(), logging.INFO),
    )
    try:
        import structlog

        structlog.configure(
            processors=[
                structlog.stdlib.filter_by_level,
                structlog.stdlib.add_logger_name,
                structlog.stdlib.add_log_level,
                structlog.stdlib.PositionalArgumentsFormatter(),
                structlog.processors.TimeStamper(fmt="iso"),
                structlog.processors.StackInfoRenderer(),
                structlog.processors.format_exc_info,
                structlog.processors.UnicodeDecoder(),
                structlog.processors.JSONRenderer(),
            ],
            wrapper_class=structlog.stdlib.BoundLogger,
            context_class=dict,
            logger_factory=structlog.stdlib.LoggerFactory(),
            cache_logger_on_first_use=True,
        )
    except ImportError:
        pass


def get_logger(name: str) -> Any:
    """Get a structured logger, falling back to stdlib logger if structlog is absent."""
    try:
        import structlog
        return structlog.get_logger(name)
    except ImportError:
        return _StdlibLoggerWrapper(logging.getLogger(name))
