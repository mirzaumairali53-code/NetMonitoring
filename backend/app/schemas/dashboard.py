"""Dashboard and misc response schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel

from app.schemas.alert import AlertOut
from app.schemas.metric import ChartSeries


class DeviceStatusRow(BaseModel):
    id: int
    name: str
    hostname: str
    status: str
    last_seen: Optional[datetime] = None
    cpu_usage: Optional[float] = None
    memory_usage: Optional[float] = None
    disk_usage: Optional[float] = None


class DashboardSummary(BaseModel):
    generated_at: datetime
    range_label: str
    total_devices: int
    online_devices: int
    offline_devices: int
    active_alerts: int
    critical_alerts: int
    metrics_in_range: int
    devices: list[DeviceStatusRow]
    recent_alerts: list[AlertOut]
    charts: ChartSeries


class HealthResponse(BaseModel):
    status: str
    database: str
    version: str


class MessageResponse(BaseModel):
    message: str
