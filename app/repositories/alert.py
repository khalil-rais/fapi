import uuid
from datetime import datetime

from sqlalchemy import and_, func, not_, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.alert import Alert
from app.models.command import Command
from app.models.enums import (
    AlertRule,
    AlertSeverity,
    AlertStatus,
    CommandStatus,
    CommandType,
    GatewayStatus,
)
from app.models.gateway import Gateway
from app.models.heating_system import HeatingSystem
from app.models.telemetry import Telemetry


class AlertRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def commit(self) -> None:
        await self._session.commit()

    async def lock_heating_system(self, system_id: uuid.UUID) -> HeatingSystem | None:
        """Serialisiert die Auswertung je Anlage bis zum Ende der Transaktion."""
        return await self._session.scalar(
            select(HeatingSystem)
            .where(HeatingSystem.id == system_id)
            .with_for_update(key_share=True)
        )

    async def latest_measurement_at(self, system_id: uuid.UUID) -> datetime | None:
        return await self._session.scalar(
            select(func.max(Telemetry.timestamp)).where(Telemetry.heating_system_id == system_id)
        )

    async def target_flow_temp_changed_at(self, system_id: uuid.UUID) -> datetime | None:
        """Zeitpunkt der letzten per Befehl bestätigten Sollwertänderung."""
        return await self._session.scalar(
            select(func.max(Command.acknowledged_at)).where(
                Command.heating_system_id == system_id,
                Command.command_type == CommandType.SET_FLOW_TEMPERATURE,
                Command.status == CommandStatus.ACKNOWLEDGED,
            )
        )

    async def flow_temp_low_since(
        self, system_id: uuid.UUID, *, below_c: float, since: datetime, until: datetime
    ) -> datetime | None:
        """Beginn der ununterbrochenen Phase, in der die Anlage aktiv und zu kalt ist."""
        in_window = and_(
            Telemetry.heating_system_id == system_id,
            Telemetry.timestamp >= since,
            Telemetry.timestamp <= until,
        )
        is_low = and_(Telemetry.is_active, Telemetry.flow_temp_c < below_c)
        last_ok = await self._session.scalar(
            select(func.max(Telemetry.timestamp)).where(in_window, not_(is_low))
        )
        stmt = select(func.min(Telemetry.timestamp)).where(in_window)
        if last_ok is not None:
            stmt = stmt.where(Telemetry.timestamp > last_ok)
        return await self._session.scalar(stmt)

    async def open(
        self,
        *,
        system_id: uuid.UUID,
        rule: AlertRule,
        severity: AlertSeverity,
        message: str,
        triggered_at: datetime,
        gateway_id: uuid.UUID | None = None,
    ) -> bool:
        """Legt einen Alarm an, sofern für diese Störung noch keiner offen ist."""
        stmt = (
            insert(Alert)
            .values(
                heating_system_id=system_id,
                gateway_id=gateway_id,
                rule_code=rule,
                severity=severity,
                message=message,
                triggered_at=triggered_at,
            )
            .on_conflict_do_nothing()
            .returning(Alert.id)
        )
        return (await self._session.execute(stmt)).first() is not None

    async def resolve(self, *, system_id: uuid.UUID, rule: AlertRule, at: datetime) -> bool:
        stmt = (
            update(Alert)
            .where(
                Alert.heating_system_id == system_id,
                Alert.rule_code == rule,
                Alert.status != AlertStatus.RESOLVED,
            )
            .values(status=AlertStatus.RESOLVED, resolved_at=at)
            .returning(Alert.id)
        )
        return (await self._session.execute(stmt)).first() is not None

    async def mark_stale_gateways_offline(self, cutoff: datetime) -> None:
        await self._session.execute(
            update(Gateway)
            .where(Gateway.last_seen_at < cutoff, Gateway.status == GatewayStatus.ONLINE)
            .values(status=GatewayStatus.OFFLINE)
        )

    async def stale_gateways_without_alert(self, cutoff: datetime) -> list[Gateway]:
        has_open_alert = (
            select(Alert.id)
            .where(
                Alert.gateway_id == Gateway.id,
                Alert.heating_system_id == Gateway.heating_system_id,
                Alert.rule_code == AlertRule.GATEWAY_TIMEOUT,
                Alert.status != AlertStatus.RESOLVED,
            )
            .exists()
        )
        stmt = (
            select(Gateway)
            .join(HeatingSystem, HeatingSystem.id == Gateway.heating_system_id)
            .where(
                Gateway.last_seen_at < cutoff,
                HeatingSystem.is_archived.is_(False),
                Gateway.is_archived.is_(False),
                ~has_open_alert,
            )
        )
        return list((await self._session.scalars(stmt)).all())

    async def resolve_recovered_gateways(self, cutoff: datetime, at: datetime) -> int:
        # Ein archiviertes Gateway meldet sich nie wieder, sein Alarm bliebe sonst ewig offen.
        recovered = select(Gateway.id).where(
            or_(Gateway.last_seen_at >= cutoff, Gateway.is_archived.is_(True))
        )
        stmt = (
            update(Alert)
            .where(
                Alert.rule_code == AlertRule.GATEWAY_TIMEOUT,
                Alert.status != AlertStatus.RESOLVED,
                Alert.gateway_id.in_(recovered),
            )
            .values(status=AlertStatus.RESOLVED, resolved_at=at)
            .returning(Alert.id)
            .execution_options(synchronize_session=False)
        )
        return len((await self._session.execute(stmt)).all())

    async def get(self, alert_id: uuid.UUID) -> Alert | None:
        return await self._session.get(Alert, alert_id, populate_existing=True)

    async def acknowledge(self, alert_id: uuid.UUID, at: datetime) -> bool:
        """Bestätigt nur aktive Alarme; die Bedingung schützt vor gleichzeitigem Auflösen."""
        stmt = (
            update(Alert)
            .where(Alert.id == alert_id, Alert.status == AlertStatus.ACTIVE)
            .values(status=AlertStatus.ACKNOWLEDGED, acknowledged_at=at)
            .returning(Alert.id)
        )
        updated = (await self._session.execute(stmt)).first() is not None
        await self._session.commit()
        return updated

    async def list(
        self,
        *,
        limit: int,
        offset: int,
        heating_system_id: uuid.UUID | None = None,
        status: AlertStatus | None = None,
        severity: AlertSeverity | None = None,
    ) -> tuple[list[Alert], int]:
        stmt = select(Alert)
        if heating_system_id is not None:
            stmt = stmt.where(Alert.heating_system_id == heating_system_id)
        if status is not None:
            stmt = stmt.where(Alert.status == status)
        if severity is not None:
            stmt = stmt.where(Alert.severity == severity)

        total = await self._session.scalar(select(func.count()).select_from(stmt.subquery()))
        rows = await self._session.scalars(
            stmt.order_by(Alert.triggered_at.desc(), Alert.id).limit(limit).offset(offset)
        )
        return [*rows.all()], total or 0
