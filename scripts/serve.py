#!/usr/bin/env python3
"""
Start the LLM Guard API server.

Usage:
    python scripts/serve.py
    python scripts/serve.py --host 0.0.0.0 --port 8000 --workers 2
    python scripts/serve.py --config config/scanners.yml --log-level DEBUG
    python scripts/serve.py --help
"""

import argparse
import logging
import os

import uvicorn

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--host",
        default="0.0.0.0",
        help="Bind address (default: 0.0.0.0)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8000,
        help="Port to listen on (default: 8000)",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=1,
        help="Number of Uvicorn workers (default: 1)",
    )
    parser.add_argument(
        "--config",
        default="./config/scanners.yml",
        help="Path to scanner configuration YAML (default: ./config/scanners.yml)",
    )
    parser.add_argument(
        "--log-level",
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"],
        help="Log level (default: INFO)",
    )
    args = parser.parse_args()

    os.environ["CONFIG_FILE"] = args.config
    os.environ["LOG_LEVEL"] = args.log_level

    logger.info(
        "Starting LLM Guard API server on %s:%d with %d worker(s)",
        args.host,
        args.port,
        args.workers,
    )
    logger.info("Configuration file: %s", args.config)

    uvicorn.run(
        "src.api.app:create_app",
        host=args.host,
        port=args.port,
        workers=args.workers,
        forwarded_allow_ips="*",
        proxy_headers=True,
        timeout_keep_alive=2,
    )


if __name__ == "__main__":
    main()
