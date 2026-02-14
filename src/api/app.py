"""
FastAPI application factory.

``create_app()`` is the ASGI entry point called by Uvicorn.  It:

1. Loads the YAML configuration (with env-var substitution).
2. Configures structured logging and OpenTelemetry.
3. Initialises the scanner pipeline (eagerly or lazily).
4. Builds the FastAPI app and registers all routes and middleware.
"""

import os
from typing import Callable, List

import structlog
from fastapi import FastAPI

from llm_guard.input_scanners.base import Scanner as InputScanner
from llm_guard.output_scanners.base import Scanner as OutputScanner
from llm_guard.vault import Vault

from src.config.loader import Config, get_config
from src.auth.handlers import build_auth_dependency
from src.observability.otel import configure_otel, instrument_app
from src.observability.monitoring import configure_logger
from src.scanners.manager import get_input_scanners, get_output_scanners
from src.api.routes import register_routes

LOGGER = structlog.getLogger(__name__)

_VERSION = "0.1.0"


def _get_input_scanners_function(config: Config, vault: Vault) -> Callable:
    """Return a callable that provides cached input scanners.

    When ``lazy_load`` is enabled the scanners are not instantiated until
    the first HTTP request arrives.
    """
    scanners: List[InputScanner] = []
    if not config.app.lazy_load:
        LOGGER.debug("Loading input scanners")
        scanners = get_input_scanners(config.input_scanners, vault)

    def get_cached_scanners() -> List[InputScanner]:
        nonlocal scanners
        if not scanners and config.app.lazy_load:
            LOGGER.debug("Lazy loading input scanners")
            scanners = get_input_scanners(config.input_scanners, vault)
        return scanners

    return get_cached_scanners


def _get_output_scanners_function(config: Config, vault: Vault) -> Callable:
    """Return a callable that provides cached output scanners."""
    scanners: List[OutputScanner] = []
    if not config.app.lazy_load:
        LOGGER.debug("Loading output scanners")
        scanners = get_output_scanners(config.output_scanners, vault)

    def get_cached_scanners() -> List[OutputScanner]:
        nonlocal scanners
        if not scanners and config.app.lazy_load:
            LOGGER.debug("Lazy loading output scanners")
            scanners = get_output_scanners(config.output_scanners, vault)
        return scanners

    return get_cached_scanners


def create_app() -> FastAPI:
    """Build and return the fully-configured FastAPI application.

    The ``CONFIG_FILE`` environment variable (default
    ``./config/scanners.yml``) controls which YAML file is loaded.

    Returns:
        A ready-to-serve :class:`FastAPI` instance.
    """
    config_file = os.getenv("CONFIG_FILE", "./config/scanners.yml")
    if not config_file:
        raise ValueError("Config file is required")

    config = get_config(config_file)
    log_level = config.app.log_level
    is_debug = log_level == "DEBUG"
    configure_logger(log_level, config.app.log_json)

    configure_otel(config.app.name, config.tracing, config.metrics)

    vault = Vault()
    input_scanners_func = _get_input_scanners_function(config, vault)
    output_scanners_func = _get_output_scanners_function(config, vault)

    if config.app.scan_fail_fast:
        LOGGER.debug("Scan fail_fast mode is enabled")

    app = FastAPI(
        title=config.app.name,
        description="API to run LLM Guard scanners.",
        debug=is_debug,
        version=_VERSION,
        openapi_url="/openapi.json" if is_debug else None,
    )

    check_auth = build_auth_dependency(config.auth)
    register_routes(app, config, input_scanners_func, output_scanners_func, check_auth)

    instrument_app(app)

    return app
