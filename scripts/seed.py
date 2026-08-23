"""Seed the NetMonitor database with demo data.

Run from backend/ with the project venv and a DATABASE_URL env var:

    cd backend
    $env:DATABASE_URL = "sqlite:///./netmonitor_dev.db"
    .\\.venv\\Scripts\\python.exe ..\\scripts\\seed.py

Creates:
  * admin@example.com / Admin123!      (ADMIN)
  * viewer@example.com / Viewer123!    (USER, assigned to one device)
  * three devices with API keys (keys are printed ONCE below)
  * ~24h of historical metrics at 5-minute intervals per device
  * one active HIGH_CPU alert on db-node
"""

from __future__ import annotations

import math
import random
import sys
from datetime import timedelta
from pathlib import Path

# Make `app` importable regardless of where the script is launched from.
BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from app.database import Base, SessionLocal, engine  # noqa: E402
from app.models import Alert, Device, Metric, User  # noqa: E402
from app.models.enums import AlertSeverity, AlertStatus, AlertType, DeviceStatus, UserRole  # noqa: E402
from app.security import hash_password  # noqa: E402
from app.utils import generate_api_key, hash_api_key, utcnow  # noqa: E402

INTERVAL = timedelta(minutes=5)
HOURS_OF_HISTORY = 24


def seed() -> None:
    Base.metadata.create_all(engine)
    session = SessionLocal()
    try:
        admin = ensure_user(session, "admin", "admin@example.com", "Admin123!", UserRole.ADMIN)
        viewer = ensure_user(session, "viewer", "viewer@example.com", "Viewer123!", UserRole.USER)

        web = ensure_device(session, "web-node", "WEB-01", "10.0.0.11", "Ubuntu 24.04 LTS")
        db = ensure_device(session, "db-node", "DB-01", "10.0.0.12", "Windows Server 2022")
        file = ensure_device(session, "file-node", "FS01", "192.168.1.20", "Windows Server 2019")

        viewer.devices = [file]
        session.flush()  # assign PKs before referencing device.id below

        for device in (web, db, file):
            if not session.query(Metric).filter_by(device_id=device.id).first():
                backfill_metrics(session, device)

        if not session.query(Alert).filter_by(device_id=db.id, alert_type=AlertType.HIGH_CPU.value,
                                              status=AlertStatus.ACTIVE.value).first():
            session.add(Alert(
                device_id=db.id,
                alert_type=AlertType.HIGH_CPU.value,
                severity=AlertSeverity.CRITICAL.value,
                message="CPU usage on db-node has been above 95% for an extended period.",
                status=AlertStatus.ACTIVE.value,
                created_at=utcnow() - timedelta(minutes=12),
            ))

        session.commit()

        print("\nSeed complete.")
        print("  Admin login : admin@example.com / Admin123!")
        print("  Viewer login: viewer@example.com / Viewer123!")
        print("\nDevice API keys (shown once - store them now):")
        for d in (web, db, file):
            key = getattr(d, "_plaintext_key", None) or "(unchanged)"
            print(f"  {d.name:<10} {key}")
    finally:
        session.close()


def ensure_user(session, username: str, email: str, password: str, role: UserRole) -> User:
    user = session.query(User).filter_by(email=email).first()
    if user:
        return user
    user = User(
        username=username,
        email=email,
        hashed_password=hash_password(password),
        role=role.value,
        is_active=True,
        created_at=utcnow(),
    )
    session.add(user)
    return user


def ensure_device(session, name: str, hostname: str, ip: str, os_name: str) -> Device:
    device = session.query(Device).filter_by(name=name).first()
    if device:
        return device
    plaintext_key = generate_api_key()          # shown once in the summary output
    device = Device(
        name=name,
        hostname=hostname,
        ip_address=ip,
        operating_system=os_name,
        api_key=hash_api_key(plaintext_key),    # SHA-256 hash stored; plaintext printed once
        status=DeviceStatus.ONLINE.value,
        last_seen=utcnow(),
        created_at=utcnow(),
    )
    device._plaintext_key = plaintext_key
    session.add(device)
    return device


def backfill_metrics(session, device: Device) -> None:
    """Insert HOURS_OF_HISTORY of plausible metrics ending at 'now'."""
    rng = random.Random(device.name)
    base_cpu = {"web-node": 35, "db-node": 55, "file-node": 22}[device.name]
    now = utcnow().replace(microsecond=0)
    start = now - INTERVAL * (HOURS_OF_HISTORY * 12)
    rows = []
    steps = HOURS_OF_HISTORY * 12
    for i in range(steps):
        ts = start + INTERVAL * i
        hour = ts.hour + ts.minute / 60.0
        diurnal = 14 * math.sin((hour - 6) / 24 * 2 * math.pi)   # busy during work hours
        noise = lambda lo, hi: rng.uniform(lo, hi)               # noqa: E731
        cpu = min(99.0, max(3.0, base_cpu + diurnal + noise(-8, 8)))
        if device.name == "db-node":
            cpu = min(99.0, cpu + (18 if i >= steps - 6 else 0))  # recent spike -> alert story
        mem = min(97.0, max(15.0, 48 + diurnal / 2 + noise(-5, 10)))
        disk = min(98.0, 40 + (i / steps) * 25 + noise(0, 1))
        rows.append(Metric(
            device_id=device.id,
            cpu_usage=round(cpu, 1),
            memory_usage=round(mem, 1),
            disk_usage=round(disk, 1),
            network_upload=round(noise(50_000, 900_000), 0),
            network_download=round(noise(200_000, 4_000_000), 0),
            uptime_seconds=int(3600 * (72 + i / 120)),
            timestamp=ts,
        ))
    session.add_all(rows)


if __name__ == "__main__":
    seed()
