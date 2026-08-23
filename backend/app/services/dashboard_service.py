"""Dashboard aggregation service - all numbers computed from the database."""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import TIME_RANGES
from app.models import Alert, AlertStatus, Device, DeviceStatus, Metric, User
from app.schemas.alert import AlertOut
from app.schemas.dashboard import DashboardSummary, DeviceStatusRow
from app.services.device_service import visible_device_ids
from app.services.metric_service import (
    chart_series,
    count_metrics_in_range,
    latest_metrics_by_device,
)
from app.utils import utcnow


def _latest_by_device(db: Session, ids: set[int] | None) -> dict[int, "Metric"]:  # noqa: F821
    return {m.device_id: m for m in latest_metrics_by_device(db, ids)}


def build_summary(
    db: Session, user: User, range_label: str = "1h", recent_alert_limit: int = 8
) -> DashboardSummary:
    """Assemble every dashboard widget from live database queries."""
    range_seconds = TIME_RANGES.get(range_label, TIME_RANGES["1h"])
    cutoff = utcnow() - timedelta(seconds=range_seconds)

    device_ids = visible_device_ids(db, user)

    device_stmt = select(Device).where(Device.is_active.is_(True)).order_by(Device.name.asc())
    if device_ids is not None:
        device_ids = device_ids or {-1}
        device_stmt = device_stmt.where(Device.id.in_(device_ids))
    devices = list(db.execute(device_stmt).scalars().all())

    online = sum(1 for d in devices if d.status == DeviceStatus.ONLINE.value)

    alert_scope = device_ids if device_ids is not None else None
    active_filter = Alert.status == AlertStatus.ACTIVE.value
    active_count_stmt = select(func.count(Alert.id)).where(active_filter)
    critical_count_stmt = select(func.count(Alert.id)).where(
        active_filter, Alert.severity == "CRITICAL"
    )
    if alert_scope is not None:
        active_count_stmt = active_count_stmt.where(Alert.device_id.in_(alert_scope))
        critical_count_stmt = critical_count_stmt.where(Alert.device_id.in_(alert_scope))
    active_alerts = int(db.execute(active_count_stmt).scalar_one())
    critical_alerts = int(db.execute(critical_count_stmt).scalar_one())

    metrics_in_range = count_metrics_in_range(db, cutoff, alert_scope)

    latest = _latest_by_device(db, device_ids if device_ids is not None else None)
    device_rows = [
        DeviceStatusRow(
            id=d.id,
            name=d.name,
            hostname=d.hostname,
            status=d.status,
            last_seen=d.last_seen,
            cpu_usage=latest[d.id].cpu_usage if d.id in latest else None,
            memory_usage=latest[d.id].memory_usage if d.id in latest else None,
            disk_usage=latest[d.id].disk_usage if d.id in latest else None,
        )
        for d in devices
    ]

    recent_alert_stmt = (
        select(Alert).where(active_filter).order_by(Alert.created_at.desc()).limit(recent_alert_limit)
    )
    if alert_scope is not None:
        recent_alert_stmt = recent_alert_stmt.where(Alert.device_id.in_(alert_scope or {-1}))
    recent_alerts = list(db.execute(recent_alert_stmt).scalars().all())

    charts = chart_series(db, range_label, device_ids=device_ids)

    return DashboardSummary(
        generated_at=utcnow(),
        range_label=range_label,
        total_devices=len(devices),
        online_devices=online,
        offline_devices=len(devices) - online,
        active_alerts=active_alerts,
        critical_alerts=critical_alerts,
        metrics_in_range=metrics_in_range,
        devices=device_rows,
        recent_alerts=[AlertOut.model_validate(a) for a in recent_alerts],
        charts=charts,
    )
