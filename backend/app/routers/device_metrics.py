"""Per-device metric history endpoint (mounted under /devices)."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.dependencies import DBSession, CurrentUser
from app.schemas.common import Page, PaginationParams, paginate
from app.schemas.metric import MetricOut
from app.services import device_service, metric_service

router = APIRouter(tags=["Metrics"])


@router.get(
    "/devices/{device_id}/metrics",
    response_model=Page[MetricOut],
    summary="Metric history for one device",
)
async def device_metrics(
    device_id: int,
    db: DBSession,
    current_user: CurrentUser,
    params: PaginationParams = Depends(),
    start: datetime | None = None,
    end: datetime | None = None,
) -> Page[MetricOut]:
    try:
        device_service.get_device_scoped(db, device_id, current_user)
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, str(exc)) from exc

    rows, total = metric_service.list_metrics(
        db,
        device_id=device_id,
        start=start,
        end=end,
        page=params.page,
        page_size=params.page_size,
    )
    return paginate([MetricOut.model_validate(m) for m in rows], total, params)
