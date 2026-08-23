"""Device model - a monitored Windows machine/agent."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.enums import DeviceStatus
from app.utils import utcnow


class Device(Base):
    __tablename__ = "devices"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    hostname: Mapped[str] = mapped_column(String(255), nullable=False)
    ip_address: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    operating_system: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    # SHA-256 fingerprint of the API key; plaintext is only ever shown once.
    api_key: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), default=DeviceStatus.OFFLINE.value, nullable=False, index=True
    )
    last_seen: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=utcnow, onupdate=utcnow, nullable=False
    )

    metrics: Mapped[list["Metric"]] = relationship(  # noqa: F821
        back_populates="device", cascade="all, delete-orphan", order_by="Metric.id"
    )
    alerts: Mapped[list["Alert"]] = relationship(  # noqa: F821
        back_populates="device", cascade="all, delete-orphan"
    )
    assigned_users = relationship(
        "User", secondary="user_devices", back_populates="devices", lazy="selectin"
    )

    @property
    def is_online(self) -> bool:
        return self.status == DeviceStatus.ONLINE.value

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Device id={self.id} name={self.name!r} status={self.status}>"
