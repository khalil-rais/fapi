from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, Enum, Float, ForeignKey, Index, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin
from app.models.enums import SystemType

if TYPE_CHECKING:
    from app.models.alert import Alert
    from app.models.building import Building
    from app.models.command import Command
    from app.models.gateway import Gateway


class HeatingSystem(TimestampMixin, Base):
    __tablename__ = "heating_systems"
    __table_args__ = (
        Index("ix_heating_systems_building_id", "building_id"),
        Index("ix_heating_systems_system_type", "system_type"),
        Index("ix_heating_systems_is_archived", "is_archived"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    building_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("buildings.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    system_type: Mapped[SystemType] = mapped_column(
        Enum(SystemType, name="system_type", values_callable=lambda e: [m.value for m in e]),
        nullable=False,
    )
    nominal_power_kw: Mapped[float] = mapped_column(Float, nullable=False)
    location: Mapped[str | None] = mapped_column(String(200), nullable=True)
    target_flow_temp_c: Mapped[float | None] = mapped_column(Float, nullable=True)
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    building: Mapped[Building] = relationship(back_populates="heating_systems")
    gateways: Mapped[list[Gateway]] = relationship(
        back_populates="heating_system", cascade="all, delete-orphan"
    )
    alerts: Mapped[list[Alert]] = relationship(
        back_populates="heating_system", cascade="all, delete-orphan"
    )
    commands: Mapped[list[Command]] = relationship(
        back_populates="heating_system", cascade="all, delete-orphan"
    )
