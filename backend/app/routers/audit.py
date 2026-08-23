"""Security audit log API (admin-only)."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, Query

from app.dependencies import AdminUser, DBSession
from app.models import AuditAction, User
from app.schemas.audit import AuditLogOut
from app.schemas.common import Page, PaginationParams, paginate
from app.services.audit_service import list_audit_logs

router = APIRouter(prefix="/audit", tags=["Audit"])


@router.get(
    "",
    response_model=Page[AuditLogOut],
    summary="Query the security audit trail",
    responses={403: {"description": "Administrator privileges required"}},
)
async def query_audit_logs(
    db: DBSession,
    admin: AdminUser,
    params: PaginationParams = Depends(),
    action: AuditAction | None = None,
    user_id: int | None = None,
    device_id: int | None = None,
    start: datetime | None = None,
    end: datetime | None = None,
) -> Page[AuditLogOut]:
    rows, total = list_audit_logs(
        db,
        page=params.page,
        page_size=params.page_size,
        action=action,
        user_id=user_id,
        device_id=device_id,
        start=start,
        end=end,
    )
    return paginate([AuditLogOut.model_validate(r) for r in rows], total, params)

