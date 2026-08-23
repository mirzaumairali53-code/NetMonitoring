"""NetMonitor Windows monitoring agent.

Collects CPU / memory / disk / network / uptime metrics with psutil and posts
them to the NetMonitor backend every METRIC_INTERVAL seconds, authenticated
with the device API key via the ``X-API-Key`` header.

Usage:
    python monitor.py            # run in foreground
    pythonw.exe monitor.py       # run without a console window (Windows)

The agent never crashes on backend outages - failed reports are retried with
exponential backoff and normal operation resumes automatically.
"""

from __future__ import annotations

import logging
import signal
import sys
import time

import requests

from collector import MetricCollector
from config import AgentConfig

logger = logging.getLogger("agent")

METRICS_PATH = "/api/metrics"
HEALTH_PATH = "/api/health"


class AgentError(Exception):
    """Fatal configuration problem."""


def setup_logging(level: str) -> None:
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )


class BackendClient:
    """HTTP client with timeout + retry/backoff for transient failures."""

    def __init__(self, cfg: AgentConfig) -> None:
        self.cfg = cfg
        self.session = requests.Session()
        # NOTE: the API key travels ONLY in the header, never in a URL.
        self.session.headers.update({"X-API-Key": cfg.api_key})

    def check_backend(self) -> bool:
        try:
            response = self.session.get(
                f"{self.cfg.backend_url}{HEALTH_PATH}", timeout=self.cfg.request_timeout
            )
            return response.status_code < 500
        except requests.RequestException as exc:
            logger.warning("Backend health probe failed: %s", exc.__class__.__name__)
            return False

    def send_metrics(self, payload: dict) -> bool:
        url = f"{self.cfg.backend_url}{METRICS_PATH}"
        for attempt in range(1, self.cfg.max_retries + 1):
            try:
                response = self.session.post(url, json=payload, timeout=self.cfg.request_timeout)
                if response.status_code == 201:
                    return True
                if response.status_code == 401:
                    logger.critical(
                        "API key rejected by backend (401). Regenerate the key in "
                        "NetMonitor and update DEVICE_API_KEY."
                    )
                    return False  # retrying cannot fix bad credentials
                logger.warning(
                    "Unexpected status %s posting metrics (attempt %d/%s)",
                    response.status_code, attempt, self.cfg.max_retries,
                )
            except requests.RequestException as exc:
                logger.warning(
                    "Network error posting metrics (attempt %d/%s): %s",
                    attempt, self.cfg.max_retries, exc.__class__.__name__,
                )

            if attempt < self.cfg.max_retries:
                backoff = min(self.cfg.retry_backoff_seconds * (2 ** (attempt - 1)), 120)
                time.sleep(backoff)
        return False


def run() -> int:
    cfg = AgentConfig()
    setup_logging(cfg.log_level)
    logger.info("NetMonitor agent starting")

    errors = cfg.validate()
    if errors:
        for err in errors:
            logger.error("Configuration error: %s", err)
        return 2

    logger.info("Backend: %s | interval: %ss", cfg.backend_url, cfg.metric_interval)

    client = BackendClient(cfg)
    collector = MetricCollector()

    stopping = {"flag": False}

    def handle_signal(signum, _frame):
        logger.info("Received signal %s - shutting down", signum)
        stopping["flag"] = True

    signal.signal(signal.SIGINT, handle_signal)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, handle_signal)

    if not client.check_backend():
        logger.warning("Backend unreachable at startup - will keep retrying every cycle")

    consecutive_failures = 0
    while not stopping["flag"]:
        started = time.monotonic()
        try:
            snapshot = collector.snapshot()
            ok = client.send_metrics(snapshot)
            if ok:
                if consecutive_failures:
                    logger.info("Backend connection restored")
                consecutive_failures = 0
                logger.debug(
                    "cpu=%s%% mem=%s%% disk=%s%% up=%.0fB/s down=%.0fB/s",
                    snapshot["cpu_usage"], snapshot["memory_usage"],
                    snapshot["disk_usage"], snapshot["network_upload"],
                    snapshot["network_download"],
                )
            else:
                consecutive_failures += 1
        except Exception:  # noqa: BLE001 - agent must survive anything
            consecutive_failures += 1
            logger.exception("Unexpected error during collection cycle")

        if consecutive_failures >= 10:
            logger.error(
                "%d consecutive failures - check BACKEND_URL/network",
                consecutive_failures,
            )

        # Keep a steady cadence regardless of how long collection took.
        elapsed = time.monotonic() - started
        sleep_for = max(0.5, cfg.metric_interval - elapsed)
        end = time.monotonic() + sleep_for
        while not stopping["flag"] and time.monotonic() < end:
            time.sleep(min(0.5, end - time.monotonic()))

    logger.info("Agent stopped cleanly")
    return 0


if __name__ == "__main__":
    sys.exit(run())
