"""Metric model - one row per agent report."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, Float, ForeignKey, Index, Integer
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.utils import utcnow


class Metric(Base):
    __tablename__ = "metrics"
    __table_args__ = (
        # Hot path: "metrics for device X ordered/filtered by time".
        Index("ix_metrics_device_timestamp", "device_id", "timestamp"),
        Index("ix_metrics_timestamp", "timestamp"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    device_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("devices.id", ondelete="CASCADE"), nullable=False
    )
    cpu_usage: Mapped[float] = mapped_column(Float, nullable=False)
    memory_usage: Mapped[float] = mapped_column(Float, nullable=False)
    disk_usage: Mapped[float] = mapped_column(Float, nullable=False)
    network_upload: Mapped[Optional[float]] = mapped_column(Float, nullable=True)   # bytes/sec
    network_download: Mapped[Optional[float]] = mapped_column(Float, nullable=True)  # bytes/sec
    uptime_seconds: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)

    device = relationship("Device", back_populates="metrics")

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Metric id={self.id} device_id={self.device_id} ts={self.timestamp}>"
