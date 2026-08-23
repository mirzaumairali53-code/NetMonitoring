"""Metric endpoints: agent ingestion (API key) + dashboard queries (JWT)."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from app.config import TIME_RANGES
from app.dependencies import AgentDevice, DBSession, CurrentUser
from app.models import Device, User
from app.schemas.common import Page, PaginationParams, TimeRange, paginate
from app.schemas.metric import ChartSeries, MetricIngest, MetricOut
from app.services import device_service, metric_service

router = APIRouter(prefix="/metrics", tags=["Metrics"])


@router.post(
    "",
    response_model=MetricOut,
    status_code=status.HTTP_201_CREATED,
    summary="Submit metrics + heartbeat",
    description="Authenticated with the ``X-API-Key`` header issued per device. "
    "Each accepted report also refreshes the device heartbeat.",
    responses={401: {"description": "Invalid or revoked API key"}},
)
async def submit_metrics(
    payload: MetricIngest,
    request: Request,
    db: DBSession,
    device: AgentDevice,
) -> MetricOut:
    metric = metric_service.ingest_metric(
        db, device, payload, ip=request.headers.get("x-forwarded-for", "").split(",")[0].strip() or None
    )
    return MetricOut.model_validate(metric)


@router.get("", response_model=Page[MetricOut], summary="Query historical metrics")
async def list_metrics(
    db: DBSession,
    current_user: CurrentUser,
    params: PaginationParams = Depends(),
    device_id: int | None = None,
    start: datetime | None = None,
    end: datetime | None = None,
) -> Page[MetricOut]:
    scope = device_service.visible_device_ids(db, current_user)
    if scope is not None and device_id is not None and device_id not in scope:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Device is not assigned to your account")

    rows, total = metric_service.list_metrics(
        db,
        device_ids=scope,
        device_id=device_id,
        start=start,
        end=end,
        page=params.page,
        page_size=params.page_size,
    )
    return paginate([MetricOut.model_validate(m) for m in rows], total, params)


@router.get("/charts", response_model=ChartSeries, summary="Aggregated chart series")
async def charts_endpoint(
    db: DBSession,
    current_user: CurrentUser,
    range: TimeRange = Query(default="1h"),
    device_id: int | None = None,
) -> ChartSeries:
    """Bucketed averages for the dashboard graphs."""
    scope = (
        device_service.visible_device_ids(db, current_user)
        if not current_user.is_admin
        else None
    )
    if scope is not None and device_id is not None and device_id not in scope:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Device is not assigned to your account")
    data = metric_service.chart_series(db, range, device_ids=scope, device_id=device_id)
    return ChartSeries(**data)


@router.get("/latest", response_model=list[MetricOut], summary="Latest metric per device")
async def latest_metrics(
    db: DBSession,
    current_user: CurrentUser,
) -> list[MetricOut]:
    scope = device_service.visible_device_ids(db, current_user)
    rows = metric_service.latest_metrics_by_device(db, scope)
    return [MetricOut.model_validate(m) for m in rows]
