"""Alert schemas."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models.enums import AlertSeverity, AlertStatus, AlertType
from app.schemas.device import DeviceBrief


class AlertOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    device_id: int
    alert_type: AlertType
    severity: AlertSeverity
    message: str
    status: AlertStatus
    created_at: datetime
    resolved_at: datetime | None = None
    device: DeviceBrief | None = None
