"""Dashboard aggregation endpoints (real database numbers only)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from app.dependencies import DBSession, CurrentUser
from app.schemas.common import TimeRange
from app.schemas.dashboard import DashboardSummary
from app.services.dashboard_service import build_summary

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get("/summary", response_model=DashboardSummary, summary="Dashboard summary")
async def dashboard_summary(
    db: DBSession,
    current_user: CurrentUser,
    range: TimeRange = Query(default="1h", description="Lookback window"),
) -> DashboardSummary:
    """Counts, device statuses, recent alerts and chart series for the UI."""
    return build_summary(db, current_user, range_label=range)


@router.get("/charts", response_model=dict, summary="Chart series (raw)")
async def dashboard_charts(
    db: DBSession,
    current_user: CurrentUser,
    range: TimeRange = Query(default="1h"),
    device_id: int | None = Query(default=None),
):
    from app.services import device_service, metric_service

    scope = (
        None if current_user.is_admin else device_service.visible_device_ids(db, current_user)
    )
    if scope is not None and device_id is not None and device_id not in scope:
        return {k: [] for k in ("labels", "cpu", "memory", "disk", "upload", "download")}
    data = metric_service.chart_series(db, range, device_ids=scope, device_id=device_id)
    return data
