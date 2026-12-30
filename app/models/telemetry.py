from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, desc
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Telemetry(Base):
    __tablename__ = "telemetry"
    __table_args__ = (
        Index(
            "ix_telemetry_heating_system_id_timestamp_desc",
            "heating_system_id",
            desc("timestamp"),
        ),
        # Legt create_hypertable() selbst an; hier deklariert, damit Autogenerate ihn nicht löscht.
        Index("telemetry_timestamp_idx", desc("timestamp")),
    )

    heating_system_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("heating_systems.id", ondelete="CASCADE"),
        primary_key=True,
    )
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    gateway_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("gateways.id", ondelete="CASCADE"), nullable=False
    )
    flow_temp_c: Mapped[float] = mapped_column(Float, nullable=False)
    return_temp_c: Mapped[float] = mapped_column(Float, nullable=False)
    outdoor_temp_c: Mapped[float] = mapped_column(Float, nullable=False)
    pressure_bar: Mapped[float] = mapped_column(Float, nullable=False)
    energy_kwh: Mapped[float] = mapped_column(Float, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False)
