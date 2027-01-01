import logging
import uuid
from datetime import datetime, timedelta
from typing import Protocol

from app.db.base import utc_now
from app.models.alert import Alert
from app.models.enums import AlertRule, AlertSeverity, AlertStatus
from app.models.gateway import Gateway
from app.models.heating_system import HeatingSystem
from app.schemas.telemetry import TelemetryPayload
from app.services.alert_rules import (
    FLOW_TEMP_GRACE,
    FLOW_TEMP_TOLERANCE_K,
    MIN_PRESSURE_BAR,
    SEVERITIES,
    Verdict,
    check_flow_temp,
    check_pressure,
    is_flow_temp_low,
)
from app.services.exceptions import ConflictError, NotFoundError

logger = logging.getLogger(__name__)


class AlertRepo(Protocol):
    async def commit(self) -> None: ...
    async def lock_heating_system(self, system_id: uuid.UUID) -> HeatingSystem | None: ...
    async def latest_measurement_at(self, system_id: uuid.UUID) -> datetime | None: ...
    async def target_flow_temp_changed_at(self, system_id: uuid.UUID) -> datetime | None: ...
    async def flow_temp_low_since(
        self, system_id: uuid.UUID, *, below_c: float, since: datetime, until: datetime
    ) -> datetime | None: ...
    async def open(
        self,
        *,
        system_id: uuid.UUID,
        rule: AlertRule,
        severity: AlertSeverity,
        message: str,
        triggered_at: datetime,
        gateway_id: uuid.UUID | None = None,
    ) -> bool: ...
    async def resolve(self, *, system_id: uuid.UUID, rule: AlertRule, at: datetime) -> bool: ...
    async def mark_stale_gateways_offline(self, cutoff: datetime) -> None: ...
    async def stale_gateways_without_alert(self, cutoff: datetime) -> list[Gateway]: ...
    async def resolve_recovered_gateways(self, cutoff: datetime, at: datetime) -> int: ...
    async def get(self, alert_id: uuid.UUID) -> Alert | None: ...
    async def acknowledge(self, alert_id: uuid.UUID, at: datetime) -> bool: ...
    async def list(
        self,
        *,
        limit: int,
        offset: int,
        heating_system_id: uuid.UUID | None = None,
        status: AlertStatus | None = None,
        severity: AlertSeverity | None = None,
    ) -> tuple[list[Alert], int]: ...


class AlertService:
    def __init__(self, repo: AlertRepo) -> None:
        self._repo = repo

    async def evaluate_telemetry(self, system_id: uuid.UUID, sample: TelemetryPayload) -> None:
        """Wertet einen gespeicherten Messwert aus und öffnet oder löst Alarme."""
        system = await self._repo.lock_heating_system(system_id)
        latest = await self._repo.latest_measurement_at(system_id)
        # Nachgelieferte ältere Messwerte sagen nichts über den aktuellen Zustand aus.
        is_outdated = latest is not None and sample.timestamp < latest
        if system is None or system.is_archived or is_outdated:
            await self._repo.commit()
            return

        await self._apply(
            system_id,
            AlertRule.LOW_PRESSURE,
            check_pressure(sample.pressure_bar),
            f"Anlagendruck {sample.pressure_bar:.2f} bar liegt unter {MIN_PRESSURE_BAR:.1f} bar.",
            sample.timestamp,
        )

        target = system.target_flow_temp_c
        verdict = check_flow_temp(
            flow_temp_c=sample.flow_temp_c,
            target_c=target,
            is_active=sample.is_active,
            low_for=await self._flow_temp_low_for(system_id, target, sample),
        )
        await self._apply(
            system_id,
            AlertRule.FLOW_TEMP_BELOW_TARGET,
            verdict,
            f"Vorlauftemperatur {sample.flow_temp_c:.1f} °C erreicht den Sollwert "
            f"{target} °C trotz aktivem Wärmeerzeuger nicht.",
            sample.timestamp,
        )
        await self._repo.commit()

    async def _flow_temp_low_for(
        self, system_id: uuid.UUID, target: float | None, sample: TelemetryPayload
    ) -> timedelta:
        if (
            target is None
            or not sample.is_active
            or not is_flow_temp_low(sample.flow_temp_c, target)
        ):
            return timedelta(0)
        window_start = sample.timestamp - 2 * FLOW_TEMP_GRACE
        # Messwerte vor einer Sollwertänderung dürfen nicht am neuen Sollwert gemessen werden.
        changed_at = await self._repo.target_flow_temp_changed_at(system_id)
        if changed_at is not None:
            window_start = max(window_start, changed_at)
        since = await self._repo.flow_temp_low_since(
            system_id,
            below_c=target - FLOW_TEMP_TOLERANCE_K,
            since=window_start,
            until=sample.timestamp,
        )
        return sample.timestamp - since if since is not None else timedelta(0)

    async def _apply(
        self, system_id: uuid.UUID, rule: AlertRule, verdict: Verdict, message: str, at: datetime
    ) -> None:
        extra = {"heating_system_id": str(system_id), "rule": rule.value}
        if verdict is Verdict.FAULT:
            opened = await self._repo.open(
                system_id=system_id,
                rule=rule,
                severity=SEVERITIES[rule],
                message=message,
                triggered_at=at,
            )
            if opened:
                logger.warning("Alert opened", extra=extra)
        elif verdict is Verdict.NORMAL and await self._repo.resolve(
            system_id=system_id, rule=rule, at=at
        ):
            logger.info("Alert resolved", extra=extra)

    async def check_gateways(self, now: datetime, max_silence: timedelta) -> None:
        """Meldet Gateways ohne Telemetrie und löst Alarme wieder erreichbarer Gateways."""
        cutoff = now - max_silence
        await self._repo.mark_stale_gateways_offline(cutoff)
        for gateway in await self._repo.stale_gateways_without_alert(cutoff):
            opened = await self._repo.open(
                system_id=gateway.heating_system_id,
                gateway_id=gateway.id,
                rule=AlertRule.GATEWAY_TIMEOUT,
                severity=SEVERITIES[AlertRule.GATEWAY_TIMEOUT],
                message=f"Gateway {gateway.serial_number} sendet seit mehr als "
                f"{max_silence.total_seconds() / 60:g} Minuten keine Telemetrie.",
                triggered_at=now,
            )
            if opened:
                logger.warning(
                    "Alert opened",
                    extra={
                        "heating_system_id": str(gateway.heating_system_id),
                        "gateway_id": str(gateway.id),
                        "rule": AlertRule.GATEWAY_TIMEOUT.value,
                    },
                )
        resolved = await self._repo.resolve_recovered_gateways(cutoff, now)
        if resolved:
            logger.info("Gateway timeout alerts resolved", extra={"count": resolved})
        await self._repo.commit()

    async def get(self, alert_id: uuid.UUID) -> Alert:
        alert = await self._repo.get(alert_id)
        if alert is None:
            raise NotFoundError(f"Alarm {alert_id} nicht gefunden.")
        return alert

    async def acknowledge(self, alert_id: uuid.UUID) -> Alert:
        await self._repo.acknowledge(alert_id, utc_now())
        alert = await self.get(alert_id)
        # Wiederholtes Bestätigen ist erlaubt und behält den ersten Zeitpunkt.
        if alert.status == AlertStatus.RESOLVED:
            raise ConflictError(f"Alarm {alert_id} ist bereits aufgelöst.")
        return alert

    async def list(
        self,
        *,
        limit: int,
        offset: int,
        heating_system_id: uuid.UUID | None = None,
        status: AlertStatus | None = None,
        severity: AlertSeverity | None = None,
    ) -> tuple[list[Alert], int]:
        return await self._repo.list(
            limit=limit,
            offset=offset,
            heating_system_id=heating_system_id,
            status=status,
            severity=severity,
        )
