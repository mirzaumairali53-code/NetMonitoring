"""Audit log schemas (admin-only API)."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models.enums import AuditAction
from app.schemas.device import DeviceBrief
from app.schemas.user import UserOut


class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    action: AuditAction
    description: str | None = None
    ip_address: str | None = None
    created_at: datetime
    user: UserOut | None = None
    device: DeviceBrief | None = None
