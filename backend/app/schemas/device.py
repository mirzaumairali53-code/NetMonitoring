"""Device schemas. API keys are returned exactly once (create / regenerate)."""

from __future__ import annotations

import ipaddress
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import DeviceStatus


def _normalise_ip(value: str | None) -> str | None:
    if value is None or str(value).strip() == "":
        return None
    return str(ipaddress.ip_address(str(value).strip()))


class DeviceBrief(BaseModel):
    """Minimal device reference embedded in other API responses."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    hostname: str


class DeviceBase(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=120)
    hostname: str = Field(min_length=1, max_length=255)
    ip_address: Optional[str] = None
    operating_system: Optional[str] = Field(default=None, max_length=255)

    @field_validator("ip_address")
    @classmethod
    def ip_valid(cls, value: Optional[str]) -> Optional[str]:
        return _normalise_ip(value)


class DeviceCreate(DeviceBase):
    pass


class DeviceUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    hostname: Optional[str] = Field(default=None, min_length=1, max_length=255)
    ip_address: Optional[str] = None
    operating_system: Optional[str] = Field(default=None, max_length=255)
    status: Optional[DeviceStatus] = None
    is_active: Optional[bool] = None

    @field_validator("ip_address")
    @classmethod
    def ip_valid(cls, value: Optional[str]) -> Optional[str]:
        return _normalise_ip(value)


class DeviceOut(BaseModel):
    """Device as seen by the dashboard - never exposes the API key."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    hostname: str
    ip_address: Optional[str] = None
    operating_system: Optional[str] = None
    status: DeviceStatus
    last_seen: Optional[datetime] = None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class DeviceWithKey(DeviceOut):
    """Returned once on creation/key regeneration with the plaintext key."""

    api_key: str


class ApiKeyResponse(BaseModel):
    device_id: int
    api_key: str
    message: str = (
        "Store this API key now - it is hashed server-side and cannot be retrieved again."
    )
