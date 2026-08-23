"""Audit trail service.

Only meaningful state changes are audited - heartbeats and metric posts are
deliberately excluded to keep the table useful and small.
"""

from __future__ import annotations

import logging

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import AuditAction, AuditLog
from app.utils import utcnow

logger = logging.getLogger("app.audit")


def record_audit(
    db: Session,
    action: AuditAction,
    *,
    user_id: int | None = None,
    device_id: int | None = None,
    description: str | None = None,
    ip_address: str | None = None,
) -> AuditLog:
    """Persist an audit entry immediately (own transaction)."""
    entry = AuditLog(
        user_id=user_id,
        device_id=device_id,
        action=action.value if isinstance(action, AuditAction) else str(action),
        description=description,
        ip_address=ip_address,
        created_at=utcnow(),
    )
    db.add(entry)
    db.commit()
    logger.info("AUDIT %s (user=%s device=%s)", entry.action, user_id, device_id)
    return entry


def list_audit_logs(
    db: Session,
    *,
    page: int = 1,
    page_size: int = 20,
    action: AuditAction | None = None,
    user_id: int | None = None,
    device_id: int | None = None,
    start: object | None = None,
    end: object | None = None,
) -> tuple[list[AuditLog], int]:
    """Filtered + paginated audit log listing."""
    stmt = select(AuditLog)
    count_stmt = select(func.count(AuditLog.id))

    filters = []
    if action is not None:
        filters.append(AuditLog.action == action.value)
    if user_id is not None:
        filters.append(AuditLog.user_id == user_id)
    if device_id is not None:
        filters.append(AuditLog.device_id == device_id)
    if start is not None:
        filters.append(AuditLog.created_at >= start)  # type: ignore[arg-type]
    if end is not None:
        filters.append(AuditLog.created_at <= end)  # type: ignore[arg-type]

    for f in filters:
        stmt = stmt.where(f)
        count_stmt = count_stmt.where(f)

    total = db.execute(count_stmt).scalar_one()
    rows = db.execute(
        stmt.order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).scalars().all()
    return list(rows), int(total)
