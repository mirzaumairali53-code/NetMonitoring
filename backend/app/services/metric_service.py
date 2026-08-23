"""Metric ingestion and query services (agent-facing hot path)."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import Integer, extract, func, select
from sqlalchemy.orm import Session

from app.config import TIME_RANGES
from app.models import AlertType, Device, Metric
from app.schemas.metric import MetricIngest
from app.services.alert_service import evaluate_metric_alerts, resolve_active_alert
from app.services.device_service import mark_online
from app.utils import epoch_seconds, utcnow

logger = logging.getLogger("app.metrics")

# Chart bucket sizes (seconds) per dashboard time-range label.
RANGE_BUCKETS: dict[str, int] = {
    "15m": 30,
    "1h": 60,
    "6h": 300,
    "24h": 900,
    "7d": 7200,
}

EMPTY_SERIES: dict[str, list] = {
    "labels": [],
    "cpu": [],
    "memory": [],
    "disk": [],
    "upload": [],
    "download": [],
}


def ingest_metric(
    db: Session, device: Device, payload: MetricIngest, ip: str | None = None
) -> Metric:
    """Store one report, refresh the heartbeat and run alert rules."""
    was_transitioned = mark_online(db, device, ip)
    if was_transitioned:
        # OFFLINE -> ONLINE recovery closes any DEVICE_OFFLINE alert.
        resolve_active_alert(db, device, AlertType.DEVICE_OFFLINE, ip_address=ip)

    metric = Metric(
        device_id=device.id,
        cpu_usage=payload.cpu_usage,
        memory_usage=payload.memory_usage,
        disk_usage=payload.disk_usage,
        network_upload=payload.network_upload,
        network_download=payload.network_download,
        uptime_seconds=payload.uptime_seconds,
        timestamp=utcnow(),
    )
    db.add(metric)
    db.commit()
    db.refresh(metric)

    evaluate_metric_alerts(db, device, metric)
    return metric


# ------------------------------------------------------------------- queries


def list_metrics(
    db: Session,
    *,
    device_ids: set[int] | None = None,
    device_id: int | None = None,
    start: datetime | None = None,
    end: datetime | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[Metric], int]:
    stmt = select(Metric).order_by(Metric.timestamp.desc(), Metric.id.desc())
    count_stmt = select(func.count(Metric.id))

    if device_ids is not None:
        if not device_ids:
            return [], 0
        f = Metric.device_id.in_(device_ids)
        stmt = stmt.where(f)
        count_stmt = count_stmt.where(f)
    if device_id is not None:
        f = Metric.device_id == device_id
        stmt = stmt.where(f)
        count_stmt = count_stmt.where(f)
    if start is not None:
        f = Metric.timestamp >= start
        stmt = stmt.where(f)
        count_stmt = count_stmt.where(f)
    if end is not None:
        f = Metric.timestamp <= end
        stmt = stmt.where(f)
        count_stmt = count_stmt.where(f)

    total = db.execute(count_stmt).scalar_one()
    rows = db.execute(stmt.offset((page - 1) * page_size).limit(page_size)).scalars().all()
    return list(rows), int(total)


def latest_metrics_by_device(db: Session, device_ids: set[int] | None = None) -> list[Metric]:
    """Most recent metric row per device (portable max-id join)."""
    subq = (
        select(Metric.device_id, func.max(Metric.id).label("max_id"))
        .group_by(Metric.device_id)
        .subquery()
    )
    stmt = select(Metric).join(subq, Metric.id == subq.c.max_id)
    if device_ids is not None:
        if not device_ids:
            return []
        stmt = stmt.where(Metric.device_id.in_(device_ids))
    return list(db.execute(stmt).scalars().all())


def count_metrics_in_range(db: Session, start: datetime, device_ids: set[int] | None) -> int:
    stmt = select(func.count(Metric.id)).where(Metric.timestamp >= start)
    if device_ids is not None:
        if not device_ids:
            return 0
        stmt = stmt.where(Metric.device_id.in_(device_ids))
    return int(db.execute(stmt).scalar_one())


# ------------------------------------------------------------ chart series


def _bucket_expression(dialect_name: str, bucket_seconds: int):
    """SQL epoch-bucket expression for the given engine dialect."""
    if dialect_name == "postgresql":
        return func.floor(extract("epoch", Metric.timestamp) / bucket_seconds) * bucket_seconds
    # SQLite: strftime('%s', ts) yields numeric text; cast before arithmetic.
    return (
        func.cast(func.strftime("%s", Metric.timestamp), Integer)
        / bucket_seconds
        * bucket_seconds
    )


def _epoch_to_label(epoch_seconds: float, range_seconds: int) -> str:
    dt = datetime.fromtimestamp(epoch_seconds, tz=timezone.utc).replace(tzinfo=None)
    fmt = "%H:%M" if range_seconds <= 86400 else "%m-%d %H:%M"
    return dt.strftime(fmt)


def chart_series(
    db: Session,
    range_label: str,
    *,
    device_ids: set[int] | None = None,
    device_id: int | None = None,
) -> dict:
    """Averaged per-bucket series for dashboard charts (SQL-side aggregation)."""
    range_seconds = TIME_RANGES.get(range_label, TIME_RANGES["1h"])
    bucket_seconds = RANGE_BUCKETS.get(range_label, 60)
    cutoff_dt = utcnow() - timedelta(seconds=range_seconds)

    filters = [Metric.timestamp >= cutoff_dt]
    if device_id is not None:
        filters.append(Metric.device_id == device_id)
    elif device_ids is not None:
        if not device_ids:
            return {k: list(v) for k, v in EMPTY_SERIES.items()}
        filters.append(Metric.device_id.in_(device_ids))

    bucket_expr = _bucket_expression(
        db.bind.dialect.name if db.bind is not None else "sqlite", bucket_seconds
    )

    rows = db.execute(
        select(
            bucket_expr.label("bucket"),
            func.avg(Metric.cpu_usage),
            func.avg(Metric.memory_usage),
            func.avg(Metric.disk_usage),
            func.avg(Metric.network_upload),
            func.avg(Metric.network_download),
        )
        .where(*filters)
        .group_by("bucket")
        .order_by("bucket")
    ).all()

    series: dict[str, list] = {k: [] for k in ("labels", "cpu", "memory", "disk", "upload", "download")}
    for row in rows:
        series["labels"].append(_epoch_to_label(float(row[0]), range_seconds))
        for key, raw in zip(("cpu", "memory", "disk", "upload", "download"), row[1:], strict=False):
            series[key].append(round(float(raw), 2) if raw is not None else None)
    return series


# ------------------------------------------------------------- housekeeping


def prune_old_metrics(db: Session, days_to_keep: int = 30) -> int:
    """Housekeeping helper: delete metrics older than N days. Returns count."""
    cutoff = utcnow() - timedelta(days=days_to_keep)
    result = db.execute(Metric.__table__.delete().where(Metric.timestamp < cutoff))
    db.commit()
    deleted = result.rowcount or 0
    if deleted:
        logger.info("Pruned %d metrics older than %d days", deleted, days_to_keep)
    return int(deleted)

