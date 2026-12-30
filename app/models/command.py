from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import DateTime, Enum, ForeignKey, Index, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, utc_now
from app.models.enums import CommandStatus

if TYPE_CHECKING:
    from app.models.gateway import Gateway
    from app.models.heating_system import HeatingSystem


class Command(Base):
    __tablename__ = "commands"
    __table_args__ = (
        Index("ix_commands_heating_system_id_created_at", "heating_system_id", "created_at"),
        Index("ix_commands_gateway_id_status", "gateway_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    heating_system_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("heating_systems.id", ondelete="CASCADE"), nullable=False
    )
    gateway_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("gateways.id", ondelete="CASCADE"), nullable=False
    )
    command_type: Mapped[str] = mapped_column(String(80), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    status: Mapped[CommandStatus] = mapped_column(
        Enum(CommandStatus, name="command_status", values_callable=lambda e: [m.value for m in e]),
        default=CommandStatus.PENDING,
        nullable=False,
    )
    issued_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    heating_system: Mapped[HeatingSystem] = relationship(back_populates="commands")
    gateway: Mapped[Gateway] = relationship(back_populates="commands")
