"""Centralised logging configuration.

Secrets (passwords, tokens, full API keys) are never passed to log calls;
``app.utils.mask_secret`` is used wherever a key fragment must appear.
"""

from __future__ import annotations

import logging
import sys

LOG_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


def configure_logging(level: str = "INFO") -> None:
    """Idempotent root logger setup for API + background workers."""
    root = logging.getLogger()
    if getattr(root, "_netmonitor_configured", False):
        root.setLevel(level.upper())
        return

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter(LOG_FORMAT, datefmt=DATE_FORMAT))

    logging.basicConfig(level=level.upper(), handlers=[handler], force=True)

    # Keep third-party noise reasonable without hiding real problems.
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
    logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)

    root._netmonitor_configured = True  # type: ignore[attr-defined]
