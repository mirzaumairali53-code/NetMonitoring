"""Metric schemas (agent ingestion payload + API responses)."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.device import DeviceBrief


class MetricIngest(BaseModel):
    """Payload posted by monitoring agents, authenticated via X-API-Key."""

    model_config = ConfigDict(str_strip_whitespace=True)

    cpu_usage: float = Field(ge=0.0, le=100.0)
    memory_usage: float = Field(ge=0.0, le=100.0)
    disk_usage: float = Field(ge=0.0, le=100.0)
    network_upload: Optional[float] = Field(default=None, ge=0.0, description="Bytes per second")
    network_download: Optional[float] = Field(default=None, ge=0.0, description="Bytes per second")
    uptime_seconds: Optional[int] = Field(default=None, ge=0)


class MetricOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    device_id: int
    cpu_usage: float
    memory_usage: float
    disk_usage: float
    network_upload: Optional[float] = None
    network_download: Optional[float] = None
    uptime_seconds: Optional[int] = None
    timestamp: datetime
    device: DeviceBrief | None = None


class ChartSeries(BaseModel):
    labels: list[str]
    cpu: list[Optional[float]] = []
    memory: list[Optional[float]] = []
    disk: list[Optional[float]] = []
    upload: list[Optional[float]] = []
    download: list[Optional[float]] = []
