from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, Enum, ForeignKey, Index, String, Text, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, utc_now
from app.models.enums import AlertSeverity, AlertStatus

if TYPE_CHECKING:
    from app.models.heating_system import HeatingSystem


class Alert(Base):
    __tablename__ = "alerts"
    __table_args__ = (
        Index("ix_alerts_heating_system_id_status", "heating_system_id", "status"),
        Index(
            "ix_alerts_heating_system_id_rule_code_status",
            "heating_system_id",
            "rule_code",
            "status",
        ),
        # Höchstens ein offener Alarm je Störung, auch bei paralleler Verarbeitung.
        Index(
            "uq_alerts_open",
            "heating_system_id",
            "rule_code",
            "gateway_id",
            unique=True,
            postgresql_where=text("status <> 'resolved'"),
            postgresql_nulls_not_distinct=True,
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    heating_system_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("heating_systems.id", ondelete="CASCADE"), nullable=False
    )
    # Nur bei Störungen gesetzt, die ein einzelnes Gateway betreffen.
    gateway_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("gateways.id", ondelete="CASCADE"), nullable=True
    )
    rule_code: Mapped[str] = mapped_column(String(80), nullable=False)
    severity: Mapped[AlertSeverity] = mapped_column(
        Enum(AlertSeverity, name="alert_severity", values_callable=lambda e: [m.value for m in e]),
        nullable=False,
    )
    status: Mapped[AlertStatus] = mapped_column(
        Enum(AlertStatus, name="alert_status", values_callable=lambda e: [m.value for m in e]),
        default=AlertStatus.ACTIVE,
        nullable=False,
    )
    message: Mapped[str] = mapped_column(Text, nullable=False)
    triggered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    heating_system: Mapped[HeatingSystem] = relationship(back_populates="alerts")
