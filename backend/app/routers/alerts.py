"""Alert endpoints (read for all roles; manual resolution is admin-only)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from app.dependencies import AdminUser, DBSession, CurrentUser, client_ip
from app.models import AlertStatus, User
from app.schemas.alert import AlertOut
from app.schemas.common import Page, PaginationParams, paginate
from app.services import alert_service, device_service

router = APIRouter(prefix="/alerts", tags=["Alerts"])


def _scope_ids(db, user: User) -> set[int] | None:
    return device_service.visible_device_ids(db, user)


@router.get("", response_model=Page[AlertOut], summary="List alerts")
async def list_alerts(
    db: DBSession,
    current_user: CurrentUser,
    params: PaginationParams = Depends(),
    status_filter: AlertStatus | None = Query(default=None, alias="status"),
) -> Page[AlertOut]:
    rows, total = alert_service.list_alerts(
        db,
        status_filter=status_filter,
        device_ids=_scope_ids(db, current_user),
        page=params.page,
        page_size=params.page_size,
    )
    return paginate([AlertOut.model_validate(a) for a in rows], total, params)


@router.get("/active", response_model=list[AlertOut], summary="Currently ACTIVE alerts")
async def active_alerts(
    db: DBSession,
    current_user: CurrentUser,
) -> list[AlertOut]:
    rows, _ = alert_service.list_alerts(
        db,
        status_filter=AlertStatus.ACTIVE,
        device_ids=_scope_ids(db, current_user),
        page=1,
        page_size=100,
    )
    return [AlertOut.model_validate(a) for a in rows]


@router.put("/{alert_id}/resolve", response_model=AlertOut, summary="Resolve an alert (admin)")
async def resolve_alert(
    alert_id: int,
    request: Request,
    db: DBSession,
    admin: AdminUser,
) -> AlertOut:
    try:
        alert = alert_service.get_scoped_alert(
            db, alert_id, admin, _scope_ids(db, admin)
        )
        alert = alert_service.resolve_alert_manually(db, alert, admin, client_ip(request))
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    return AlertOut.model_validate(alert)


@router.get("/{alert_id}", response_model=AlertOut, summary="Get a single alert")
async def get_alert(
    alert_id: int,
    db: DBSession,
    current_user: CurrentUser,
) -> AlertOut:
    try:
        alert = alert_service.get_scoped_alert(db, alert_id, current_user, _scope_ids(db, current_user))
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, str(exc)) from exc
    return AlertOut.model_validate(alert)

