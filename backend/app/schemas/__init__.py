"""Schemas package - re-exported for convenient imports."""

from app.schemas.alert import AlertOut
from app.schemas.audit import AuditLogOut
from app.schemas.auth import LoginRequest, LogoutResponse, TokenResponse
from app.schemas.common import Page, PaginationParams, TimeRange, paginate
from app.schemas.dashboard import (
    ChartSeries,
    DashboardSummary,
    DeviceStatusRow,
    HealthResponse,
    MessageResponse,
)
from app.schemas.device import (
    ApiKeyResponse,
    DeviceCreate,
    DeviceOut,
    DeviceUpdate,
    DeviceWithKey,
)
from app.schemas.metric import ChartSeries as MetricChartSeries  # alias
from app.schemas.metric import MetricIngest, MetricOut
from app.schemas.user import UserCreate, UserOut, UserUpdate

__all__ = [
    "AlertOut",
    "ApiKeyResponse",
    "AuditLogOut",
    "ChartSeries",
    "DashboardSummary",
    "DeviceBrief",
    "DeviceCreate",
    "DeviceOut",
    "DeviceStatusRow",
    "DeviceUpdate",
    "DeviceWithKey",
    "HealthResponse",
    "LoginRequest",
    "LogoutResponse",
    "MessageResponse",
    "MetricChartSeries",
    "MetricIngest",
    "MetricOut",
    "Page",
    "PaginationParams",
    "TimeRange",
    "TokenResponse",
    "UserCreate",
    "UserOut",
    "UserUpdate",
    "paginate",
]
