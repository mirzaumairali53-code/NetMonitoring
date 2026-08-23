"""Device lifecycle service: CRUD, API keys, online/offline transitions."""

from __future__ import annotations

import logging

from sqlalchemy import func, select
from sqlalchemy import Integer
from sqlalchemy.orm import Session

from app.config import settings
from app.models import (
    AuditAction,
    Device,
    DeviceStatus,
    User,
    user_devices,
)
from app.schemas.device import DeviceCreate, DeviceUpdate
from app.services.audit_service import record_audit
from app.utils import epoch_seconds, generate_api_key, hash_api_key, utcnow

logger = logging.getLogger("app.devices")


def create_device(db: Session, payload: DeviceCreate, actor: User | None, ip: str | None) -> tuple[Device, str]:
    """Register a new device. Returns (device, plaintext_api_key)."""
    plaintext_key = generate_api_key()
    device = Device(
        name=payload.name,
        hostname=payload.hostname,
        ip_address=payload.ip_address,
        operating_system=payload.operating_system,
        api_key=hash_api_key(plaintext_key),
        status=DeviceStatus.OFFLINE.value,
    )
    db.add(device)
    db.commit()
    db.refresh(device)

    record_audit(
        db,
        AuditAction.DEVICE_CREATED,
        user_id=actor.id if actor else None,
        device_id=device.id,
        description=f"Device '{device.name}' ({device.hostname}) registered",
        ip_address=ip,
    )
    return device, plaintext_key


def regenerate_api_key(db: Session, device: Device, actor: User, ip: str | None) -> str:
    """Rotate a device API key; plaintext shown once to the caller."""
    plaintext_key = generate_api_key()
    device.api_key = hash_api_key(plaintext_key)
    device.updated_at = utcnow()
    db.commit()

    record_audit(
        db,
        AuditAction.API_KEY_REGENERATED,
        user_id=actor.id,
        device_id=device.id,
        description=f"API key regenerated for device '{device.name}'",
        ip_address=ip,
    )
    return plaintext_key


def update_device(
    db: Session, device: Device, payload: DeviceUpdate, actor: User, ip: str | None
) -> Device:
    changed: list[str] = []
    for field in ("name", "hostname", "ip_address", "operating_system", "status", "is_active"):
        value = getattr(payload, field)
        if value is not None:
            new_value = value.value if hasattr(value, "value") else value
            old_value = getattr(device, field)
            if old_value != new_value:
                setattr(device, field, new_value)
                changed.append(field)
    device.updated_at = utcnow()
    db.commit()
    db.refresh(device)

    if changed:
        record_audit(
            db,
            AuditAction.DEVICE_UPDATED,
            user_id=actor.id,
            device_id=device.id,
            description=f"Device '{device.name}' updated fields: {', '.join(changed)}",
            ip_address=ip,
        )
    return device


def deactivate_device(db: Session, device: Device, actor: User, ip: str | None) -> Device:
    """Soft-delete: agents lose access immediately, history is preserved."""
    device.is_active = False
    if device.status == DeviceStatus.ONLINE.value:
        device.status = DeviceStatus.OFFLINE.value
    device.updated_at = utcnow()
    db.commit()

    record_audit(
        db,
        AuditAction.DEVICE_DELETED,
        user_id=actor.id,
        device_id=device.id,
        description=f"Device '{device.name}' deactivated",
        ip_address=ip,
    )
    return device


# --------------------------------------------------------------------- scoping


def visible_device_ids(db: Session, user: User) -> set[int] | None:
    """None means unrestricted (admins); otherwise the assigned ids."""
    if user.is_admin:
        return None
    rows = db.execute(
        select(user_devices.c.device_id).where(user_devices.c.user_id == user.id)
    ).scalars().all()
    return set(rows)


def apply_device_scope(stmt, user: User, db: Session):
    ids = visible_device_ids(db, user)
    if ids is None:
        return stmt
    if not ids:
        return stmt.where(Device.id == -1)  # no assignments -> empty result
    return stmt.where(Device.id.in_(ids))


def list_devices(
    db: Session,
    user: User,
    *,
    include_inactive: bool = False,
    page: int = 1,
    page_size: int = 20,
    status_filter: DeviceStatus | None = None,
) -> tuple[list[Device], int]:
    stmt = select(Device).order_by(Device.name.asc())
    count_stmt = select(func.count(Device.id))

    if not include_inactive or not user.is_admin:
        active_filter = Device.is_active.is_(True)
        stmt = stmt.where(active_filter)
        count_stmt = count_stmt.where(active_filter)
    if status_filter is not None:
        f = Device.status == status_filter.value
        stmt = stmt.where(f)
        count_stmt = count_stmt.where(f)

    stmt = apply_device_scope(stmt, user, db)
    count_stmt = apply_device_scope(count_stmt, user, db)

    total = db.execute(count_stmt).scalar_one()
    rows = db.execute(stmt.offset((page - 1) * page_size).limit(page_size)).scalars().all()
    return list(rows), int(total)


def get_device_scoped(db: Session, device_id: int, user: User) -> Device:
    """Fetch a device enforcing role scoping; raises PermissionError/404 via caller mapping."""
    device = db.get(Device, device_id)
    if device is None or (not device.is_active and not user.is_admin):
        raise LookupError("Device not found")
    if not user.is_admin and device.id not in (visible_device_ids(db, user) or set()):
        raise PermissionError("Device is not assigned to your account")
    return device


# ------------------------------------------------------- heartbeat transitions


def mark_online(db: Session, device: Device, ip: str | None = None) -> bool:
    """Transition OFFLINE -> ONLINE. Returns True when a transition happened."""
    was_offline = device.status != DeviceStatus.ONLINE.value
    device.status = DeviceStatus.ONLINE.value
    device.last_seen = utcnow()
    if was_offline:
        record_audit(
            db,
            AuditAction.DEVICE_ONLINE,
            device_id=device.id,
            description=(
                f"Device '{device.name}' came ONLINE"
                + (f" from {ip}" if ip else "")
            ),
            ip_address=ip,
        )
    return was_offline


def mark_offline_devices(db: Session) -> int:
    """Sweep: flip stale ONLINE devices to OFFLINE, audit + alert each one.

    Returns the number of devices transitioned.
    """
    from app.services.alert_service import ensure_offline_alert

    cutoff_epoch = epoch_seconds(utcnow()) - settings.OFFLINE_THRESHOLD_SECONDS

    is_sqlite = db.bind is not None and db.bind.dialect.name == "sqlite"
    if is_sqlite:
        stale_condition = func.cast(func.strftime("%s", Device.last_seen), Integer) < int(
            cutoff_epoch
        )
    else:
        stale_condition = func.extract("epoch", Device.last_seen) < cutoff_epoch

    stale = (
        db.execute(
            select(Device).where(
                Device.is_active.is_(True),
                Device.status == DeviceStatus.ONLINE.value,
                Device.last_seen.is_not(None),
                stale_condition,
            )
        )
        .scalars()
        .all()
    )
    for device in stale:
        device.status = DeviceStatus.OFFLINE.value
        device.updated_at = utcnow()
        record_audit(
            db,
            AuditAction.DEVICE_OFFLINE,
            device_id=device.id,
            description=(
                f"Device '{device.name}' went OFFLINE "
                f"(no heartbeat for more than {settings.OFFLINE_THRESHOLD_SECONDS}s)"
            ),
        )
        ensure_offline_alert(db, device)
    if stale:
        db.commit()
        logger.info("Marked %d device(s) OFFLINE", len(stale))
    return len(stale)

