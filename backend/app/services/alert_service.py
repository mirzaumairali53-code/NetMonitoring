"""Alert engine: rule evaluation, deduplication and resolution.

Dedup contract: at most one ACTIVE alert per (device, alert_type). Repeated
breaches update/escalate the existing alert instead of creating duplicates.
Recovery resolves the alert and stamps ``resolved_at``.
"""

from __future__ import annotations

import logging

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import (
    Alert,
    AlertSeverity,
    AlertStatus,
    AlertType,
    AuditAction,
    Device,
    Metric,
    User,
)
from app.services.audit_service import record_audit
from app.utils import utcnow

logger = logging.getLogger("app.alerts")

_RULE_THRESHOLDS: dict[AlertType, str] = {
    AlertType.HIGH_CPU: "ALERT_CPU_THRESHOLD",
    AlertType.HIGH_MEMORY: "ALERT_MEMORY_THRESHOLD",
    AlertType.LOW_DISK: "ALERT_DISK_THRESHOLD",
}


def threshold_for(alert_type: AlertType) -> float:
    return float(getattr(settings, _RULE_THRESHOLDS[alert_type]))


def severity_for(value: float) -> AlertSeverity:
    """WARNING by default; CRITICAL once the critical bar is crossed."""
    if value >= settings.ALERT_CRITICAL_SEVERITY_AT:
        return AlertSeverity.CRITICAL
    return AlertSeverity.WARNING


def _active_alert(db: Session, device_id: int, alert_type: AlertType) -> Alert | None:
    stmt = select(Alert).where(
        Alert.device_id == device_id,
        Alert.alert_type == alert_type.value,
        Alert.status == AlertStatus.ACTIVE.value,
    )
    return db.execute(stmt).scalars().first()


def _message(device: Device, alert_type: AlertType, value: float, threshold: float) -> str:
    label = {
        AlertType.HIGH_CPU: "CPU usage",
        AlertType.HIGH_MEMORY: "Memory usage",
        AlertType.LOW_DISK: "Disk usage",
    }[alert_type]
    return f"{device.name}: {label} {value:.1f}% exceeded {threshold:.0f}%"


def ensure_threshold_alert(
    db: Session, device: Device, alert_type: AlertType, value: float
) -> Alert | None:
    """Create (or escalate) the ACTIVE alert for a breached rule."""
    threshold = threshold_for(alert_type)
    severity = severity_for(value)

    existing = _active_alert(db, device.id, alert_type)
    if existing is not None:
        # Escalate WARNING -> CRITICAL in place; never duplicate.
        if existing.severity != severity.value and severity == AlertSeverity.CRITICAL:
            existing.severity = severity.value
            existing.message = _message(device, alert_type, value, threshold)
            db.commit()
            logger.info(
                "Alert %s escalated to %s for device=%s", alert_type.value, severity.value, device.id
            )
        return None  # no new alert row created

    alert = Alert(
        device_id=device.id,
        alert_type=alert_type.value,
        severity=severity.value,
        message=_message(device, alert_type, value, threshold),
        status=AlertStatus.ACTIVE.value,
    )
    db.add(alert)
    db.commit()
    record_audit(
        db,
        AuditAction.ALERT_CREATED,
        device_id=device.id,
        description=f"[{severity.value}] {alert.message}",
    )
    return alert


def resolve_active_alert(
    db: Session,
    device: Device,
    alert_type: AlertType,
    *,
    actor: User | None = None,
    ip_address: str | None = None,
) -> bool:
    """Resolve an ACTIVE alert after recovery. Returns True if one existed."""
    alert = _active_alert(db, device.id, alert_type)
    if alert is None:
        return False
    alert.status = AlertStatus.RESOLVED.value
    alert.resolved_at = utcnow()
    db.commit()
    record_audit(
        db,
        AuditAction.ALERT_RESOLVED,
        user_id=actor.id if actor else None,
        device_id=device.id,
        description=f"{alert.alert_type} auto-resolved on '{device.name}' (metric recovered)",
        ip_address=ip_address,
    )
    return True


def ensure_offline_alert(db: Session, device: Device) -> Alert | None:
    """DEVICE_OFFLINE alerts are always CRITICAL."""
    if _active_alert(db, device.id, AlertType.DEVICE_OFFLINE) is not None:
        return None
    alert = Alert(
        device_id=device.id,
        alert_type=AlertType.DEVICE_OFFLINE.value,
        severity=AlertSeverity.CRITICAL.value,
        message=(
            f"{device.name}: no heartbeat received for more than "
            f"{settings.OFFLINE_THRESHOLD_SECONDS} seconds"
        ),
        status=AlertStatus.ACTIVE.value,
    )
    db.add(alert)
    db.commit()
    record_audit(
        db,
        AuditAction.ALERT_CREATED,
        device_id=device.id,
        description=f"[{AlertSeverity.CRITICAL.value}] {alert.message}",
    )
    return alert


# ------------------------------------------------------------- metric pipeline


def evaluate_metric_alerts(db: Session, device: Device, metric: Metric) -> None:
    """Apply CPU/memory/disk rules to a freshly ingested metric."""
    checks: list[tuple[AlertType, float]] = [
        (AlertType.HIGH_CPU, metric.cpu_usage),
        (AlertType.HIGH_MEMORY, metric.memory_usage),
        (AlertType.LOW_DISK, metric.disk_usage),
    ]
    for alert_type, value in checks:
        if value >= threshold_for(alert_type):
            ensure_threshold_alert(db, device, alert_type, float(value))
        else:
            resolve_active_alert(db, device, alert_type)


# ------------------------------------------------------------------- queries


def list_alerts(
    db: Session,
    *,
    status_filter: AlertStatus | None = None,
    device_ids: set[int] | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[Alert], int]:
    stmt = select(Alert).order_by(Alert.created_at.desc(), Alert.id.desc())
    count_stmt = select(func.count(Alert.id))
    if status_filter is not None:
        f = Alert.status == status_filter.value
        stmt = stmt.where(f)
        count_stmt = count_stmt.where(f)
    if device_ids is not None:
        if not device_ids:
            return [], 0
        f = Alert.device_id.in_(device_ids)
        stmt = stmt.where(f)
        count_stmt = count_stmt.where(f)
    total = db.execute(count_stmt).scalar_one()
    rows = db.execute(stmt.offset((page - 1) * page_size).limit(page_size)).scalars().all()
    return list(rows), int(total)


def get_scoped_alert(db: Session, alert_id: int, user: User, allowed_device_ids: set[int] | None) -> Alert:
    alert = db.get(Alert, alert_id)
    if alert is None:
        raise LookupError("Alert not found")
    if allowed_device_ids is not None and alert.device_id not in allowed_device_ids:
        raise PermissionError("Alert is outside your assigned devices")
    return alert


def resolve_alert_manually(
    db: Session, alert: Alert, actor: User, ip_address: str | None
) -> Alert:
    if alert.status == AlertStatus.RESOLVED.value:
        raise ValueError("Alert is already resolved")
    alert.status = AlertStatus.RESOLVED.value
    alert.resolved_at = utcnow()
    db.commit()
    record_audit(
        db,
        AuditAction.ALERT_RESOLVED,
        user_id=actor.id,
        device_id=alert.device_id,
        description=f"{alert.alert_type} manually resolved on device #{alert.device_id}",
        ip_address=ip_address,
    )
    logger.info("Alert %s manually resolved by user %s", alert.id, actor.username)
    return alert
