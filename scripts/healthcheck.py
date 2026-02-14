#!/usr/bin/env python3
"""
Container health-check script.

Hits the ``/healthz`` endpoint and exits 0 on success, 1 on failure.
Used by Docker HEALTHCHECK and Kubernetes liveness probes.

Usage:
    python scripts/healthcheck.py
    python scripts/healthcheck.py --url http://localhost:8000/healthz
"""

import argparse
import sys
import urllib.request


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--url",
        default="http://localhost:8000/healthz",
        help="Health-check URL (default: http://localhost:8000/healthz)",
    )
    args = parser.parse_args()

    try:
        with urllib.request.urlopen(args.url, timeout=5) as resp:
            if resp.status == 200:
                sys.exit(0)
    except Exception:
        pass

    sys.exit(1)


if __name__ == "__main__":
    main()
