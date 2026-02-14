"""
Logging configuration and system resource monitoring.

Provides structured logging via ``structlog`` (with JSON or console output)
and a helper that reports CPU / memory utilisation of the current process.
"""

import logging
import sys
from os import getpid
from typing import Dict, Literal, TextIO

import psutil
import structlog

from llm_guard.util import configure_logger as configure_llm_guard_logger

LOG_LEVELS = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]

EXTERNAL_LOGGERS = {"transformers"}


def configure_logger(
    log_level: LOG_LEVELS = "INFO",
    render_json: bool = False,
    stream: TextIO = sys.stdout,
) -> None:
    """Configure structured logging for the application.

    Args:
        log_level: Minimum severity to emit.
        render_json: If ``True``, emit JSON lines (for log aggregation);
            otherwise use coloured console output.
        stream: Output stream (default ``stdout``).
    """
    logging.basicConfig(
        format="%(message)s",
        level=log_level,
        stream=stream,
    )

    log_level_to_int = {
        "CRITICAL": logging.CRITICAL,
        "FATAL": logging.FATAL,
        "ERROR": logging.ERROR,
        "WARN": logging.WARNING,
        "WARNING": logging.WARNING,
        "INFO": logging.INFO,
        "DEBUG": logging.DEBUG,
        "NOTSET": logging.NOTSET,
    }

    render_processors = [structlog.dev.ConsoleRenderer()]
    if render_json:
        render_processors = [structlog.processors.JSONRenderer()]

    structlog.configure(
        context_class=dict,
        wrapper_class=structlog.make_filtering_bound_logger(
            log_level_to_int[log_level]
        ),
        logger_factory=structlog.PrintLoggerFactory(stream),
        cache_logger_on_first_use=False,
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.stdlib.PositionalArgumentsFormatter(),
            structlog.processors.StackInfoRenderer(),
            structlog.dev.set_exc_info,
            structlog.processors.format_exc_info,
            structlog.processors.UnicodeDecoder(),
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.dict_tracebacks,
        ]
        + render_processors,
    )

    for log_name in EXTERNAL_LOGGERS:
        logging.getLogger(log_name).setLevel(logging.WARNING)

    configure_llm_guard_logger(log_level, render_json, stream)


def get_resource_utilization() -> Dict:
    """Return current process CPU and memory utilisation.

    Returns:
        Dictionary with ``cpu_utilization_percent``,
        ``memory_utilization_percent``, and
        ``total_memory_available_bytes``.
    """
    process = psutil.Process(getpid())
    return {
        "cpu_utilization_percent": process.cpu_percent(),
        "memory_utilization_percent": process.memory_percent(),
        "total_memory_available_bytes": psutil.virtual_memory().total,
    }
