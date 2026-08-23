"""Small shared helpers used across the application."""

from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import datetime, timezone

API_KEY_PREFIX = "nm_"
API_KEY_BYTES = 32


def utcnow() -> datetime:
    """Naive UTC timestamp used consistently across models and queries.

    Storing timezone-naive UTC avoids aware/naive comparison issues between
    PostgreSQL and SQLite while keeping a single canonical clock.
    """
    return datetime.now(timezone.utc).replace(tzinfo=None)


_EPOCH = datetime(1970, 1, 1)


def epoch_seconds(naive_utc: datetime) -> float:
    """Correct Unix epoch for a *naive UTC* datetime.

    ``datetime.timestamp()`` would wrongly assume local time here.
    """
    return (naive_utc - _EPOCH).total_seconds()


def generate_api_key() -> str:
    """Generate a new plaintext device API key (shown once, stored hashed)."""
    return f"{API_KEY_PREFIX}{secrets.token_urlsafe(API_KEY_BYTES)}"


def hash_api_key(api_key: str) -> str:
    """SHA-256 fingerprint of an API key - what we persist in the database."""
    return hashlib.sha256(api_key.encode("utf-8")).hexdigest()


def mask_secret(value: str, visible: int = 4) -> str:
    """Mask a secret for safe logging, e.g. ``nm_ab...wxyz``."""
    if len(value) <= visible * 2:
        return "***"
    return f"{value[:visible]}...{value[-visible:]}"


def new_request_id() -> str:
    """Short correlation id for log lines / error envelopes."""
    return uuid.uuid4().hex[:12]
