"""Login rate limiting built on ``slowapi``.

Keyed by client IP (X-Forwarded-For aware so limits survive behind Nginx).
"""

from __future__ import annotations

import logging

from fastapi import Request
from slowapi import Limiter
from slowapi.util import get_remote_address

from app.config import settings

logger = logging.getLogger("app.rate_limit")


def client_key(request: Request) -> str:
    """Rate-limit key honouring reverse-proxy headers."""
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        first_hop = forwarded.split(",")[0].strip()
        if first_hop:
            return first_hop
    return get_remote_address(request)


limiter = Limiter(
    key_func=client_key,
    storage_uri="memory://",
    enabled=settings.RATE_LIMIT_ENABLED,
)
