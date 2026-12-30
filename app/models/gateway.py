from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, Enum, ForeignKey, Index, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin
from app.models.enums import GatewayStatus

if TYPE_CHECKING:
    from app.models.command import Command
    from app.models.heating_system import HeatingSystem


class Gateway(TimestampMixin, Base):
    __tablename__ = "gateways"
    __table_args__ = (
        Index("ix_gateways_heating_system_id", "heating_system_id"),
        Index("ix_gateways_status", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    heating_system_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("heating_systems.id", ondelete="CASCADE"), nullable=False
    )
    serial_number: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    status: Mapped[GatewayStatus] = mapped_column(
        Enum(GatewayStatus, name="gateway_status", values_callable=lambda e: [m.value for m in e]),
        default=GatewayStatus.OFFLINE,
        nullable=False,
    )
    firmware_version: Mapped[str] = mapped_column(String(50), nullable=False)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    heating_system: Mapped[HeatingSystem] = relationship(back_populates="gateways")
    commands: Mapped[list[Command]] = relationship(back_populates="gateway")
