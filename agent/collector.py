"""System metric collection via psutil.

All values are point-in-time snapshots; network rates are computed from the
delta between consecutive counter reads.
"""

from __future__ import annotations

import logging
import platform
import socket
import time

import psutil

logger = logging.getLogger("agent.collector")


def local_ip() -> str | None:
    """Best-effort primary outbound IPv4 (no external traffic is sent)."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("10.255.255.255", 1))  # never actually sent
        return sock.getsockname()[0]
    except OSError:
        return None
    finally:
        sock.close()


class MetricCollector:
    """Collects CPU/memory/disk/network/uptime snapshots for reporting."""

    def __init__(self) -> None:
        self._last_net = psutil.net_io_counters()
        self._last_time = time.monotonic()

    def snapshot(self) -> dict:
        cpu = self._cpu_percent()
        mem = psutil.virtual_memory()
        disk = self._disk_usage()
        upload, download = self._network_rates()

        return {
            "hostname": platform.node() or socket.gethostname(),
            "ip_address": local_ip(),
            "operating_system": f"{platform.system()} {platform.release()}",
            "cpu_usage": round(cpu, 2),
            "memory_usage": round(getattr(mem, "percent", 0.0), 2),
            "memory_available_mb": round(getattr(mem, "available", 0) / (1024 * 1024), 1),
            "disk_usage": round(disk.percent, 2),
            "disk_free_gb": round(getattr(disk, "free", 0) / (1024**3), 2),
            "network_upload": round(upload, 1),      # bytes / second
            "network_download": round(download, 1),  # bytes / second
            "uptime_seconds": int(time.time() - psutil.boot_time()),
        }

    @staticmethod
    def _cpu_percent() -> float:
        # Non-blocking interval read; falls back to instant sample on error.
        try:
            value = psutil.cpu_percent(interval=0.8)
        except Exception:  # noqa: BLE001
            value = psutil.cpu_percent()
        return float(value or 0.0)

    @staticmethod
    def _disk_usage():
        # On Windows the system drive is what admins care about most.
        path = "C:\\" if platform.system() == "Windows" else "/"
        try:
            return psutil.disk_usage(path)
        except Exception:  # noqa: BLE001
            logger.warning("disk usage unavailable for %s", path, exc_info=True)
            return psutil._ntuple_diskusage("/", 0, 0) if hasattr(psutil, "_ntuple_diskusage") else None

    def _network_rates(self) -> tuple[float, float]:
        """Upload/download in bytes per second since the previous snapshot."""
        now = time.monotonic()
        counters = psutil.net_io_counters()
        elapsed = max(now - self._last_time, 1e-6)
        upload = (counters.bytes_sent - self._last_net.bytes_sent) / elapsed
        download = (counters.bytes_recv - self._last_net.bytes_recv) / elapsed
        self._last_net = counters
        self._last_time = now
        # Counter resets (reboot of stack, NIC swap) can go negative.
        return max(upload, 0.0), max(download, 0.0)
