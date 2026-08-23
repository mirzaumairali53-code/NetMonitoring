"""Monitoring agent configuration (environment / .env driven)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field

try:  # optional convenience - plain os.environ works too
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # pragma: no cover
    pass


def _get(name: str, default: str) -> str:
    return os.environ.get(name, default).strip()


@dataclass
class AgentConfig:
    backend_url: str = field(default_factory=lambda: _get("BACKEND_URL", "http://localhost:8080").rstrip("/"))
    api_key: str = field(default_factory=lambda: _get("DEVICE_API_KEY", ""))
    metric_interval: int = field(default_factory=lambda: max(3, int(_get("METRIC_INTERVAL", "10"))))
    request_timeout: int = field(default_factory=lambda: max(2, int(_get("REQUEST_TIMEOUT", "10"))))
    max_retries: int = field(default_factory=lambda: int(_get("MAX_RETRIES", "5")))
    retry_backoff_seconds: float = field(default_factory=lambda: float(_get("RETRY_BACKOFF_SECONDS", "5")))
    log_level: str = field(default_factory=lambda: _get("LOG_LEVEL", "INFO"))

    def validate(self) -> list[str]:
        errors = []
        if not self.api_key:
            errors.append("DEVICE_API_KEY is required (register the device in NetMonitor first)")
        if not self.backend_url.startswith(("http://", "https://")):
            errors.append(f"BACKEND_URL must be an http(s) URL, got: {self.backend_url!r}")
        return errors
