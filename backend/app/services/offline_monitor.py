"""Background heartbeat monitor.

Periodically sweeps devices whose ``last_seen`` has gone stale and flips them
OFFLINE with the corresponding audit entry and DEVICE_OFFLINE alert.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging

from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.services.device_service import mark_offline_devices

logger = logging.getLogger("app.offline_monitor")

_monitor_task: asyncio.Task | None = None


def check_once(db: Session | None = None) -> int:
    """Run a single offline sweep. Tests may inject their own session."""
    if db is not None:
        return mark_offline_devices(db)
    try:
        session = SessionLocal()
    except Exception:  # noqa: BLE001 - background loop must survive DB outages
        logger.exception("Offline sweep could not open a database session")
        return 0
    try:
        return mark_offline_devices(session)
    except Exception:  # noqa: BLE001 - background loop must survive DB outages
        logger.exception("Offline sweep failed (database unavailable?)")
        return 0
    finally:
        session.close()


async def _loop(interval_seconds: int) -> None:
    logger.info("Offline monitor started (interval=%ss)", interval_seconds)
    while True:
        await asyncio.sleep(interval_seconds)
        transitioned = await asyncio.to_thread(check_once)
        if transitioned:
            logger.info("Offline sweep marked %d device(s) offline", transitioned)


def start(app_state) -> None:
    """Start the background sweep (no-op when disabled or already running)."""
    global _monitor_task
    if _monitor_task is not None and not _monitor_task.done():
        return
    from app.config import settings

    if not settings.BACKGROUND_TASKS_ENABLED:
        logger.info("Background tasks disabled - offline monitor not started")
        return

    interval = max(5, settings.OFFLINE_CHECK_INTERVAL_SECONDS)
    _monitor_task = asyncio.create_task(_loop(interval))
    app_state.offline_monitor_task = _monitor_task


async def stop() -> None:
    """Cancel the background sweep on shutdown."""
    global _monitor_task
    if _monitor_task is not None:
        _monitor_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await _monitor_task
        logger.info("Offline monitor stopped")
        _monitor_task = None
