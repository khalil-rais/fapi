import uuid
from datetime import datetime
from typing import Protocol

from app.models.enums import SystemType
from app.models.heating_system import HeatingSystem
from app.repositories.analytics import EfficiencyAggregates
from app.schemas.analytics import (
    EfficiencyReportResponse,
    TelemetryBucket,
    TelemetryInterval,
    TelemetrySeriesResponse,
)
from app.services.exceptions import NotFoundError

# Geschätzte Emissionsfaktoren in kg CO₂ pro kWh Endenergie (Richtwerte nach Anlagentyp).
EMISSION_FACTORS_KG_PER_KWH: dict[SystemType, float] = {
    SystemType.GAS: 0.201,
    SystemType.DISTRICT_HEATING: 0.150,
    SystemType.HEAT_PUMP: 0.120,
    SystemType.HYBRID: 0.160,
}


class HeatingSystemLookup(Protocol):
    async def get(self, system_id: uuid.UUID) -> HeatingSystem | None: ...


class AnalyticsRepo(Protocol):
    async def get_telemetry_series(
        self,
        *,
        heating_system_id: uuid.UUID,
        from_ts: datetime,
        to_ts: datetime,
        interval: TelemetryInterval,
    ) -> list[TelemetryBucket]: ...

    async def get_efficiency_aggregates(
        self,
        *,
        heating_system_id: uuid.UUID,
        from_ts: datetime,
        to_ts: datetime,
    ) -> EfficiencyAggregates: ...


class AnalyticsService:
    def __init__(self, repo: AnalyticsRepo, heating_systems: HeatingSystemLookup) -> None:
        self._repo = repo
        self._heating_systems = heating_systems

    async def get_telemetry_series(
        self,
        *,
        heating_system_id: uuid.UUID,
        from_ts: datetime,
        to_ts: datetime,
        interval: TelemetryInterval,
    ) -> TelemetrySeriesResponse:
        if await self._heating_systems.get(heating_system_id) is None:
            raise NotFoundError(f"Heizungsanlage {heating_system_id} nicht gefunden.")
        points = await self._repo.get_telemetry_series(
            heating_system_id=heating_system_id,
            from_ts=from_ts,
            to_ts=to_ts,
            interval=interval,
        )
        return TelemetrySeriesResponse(
            heating_system_id=heating_system_id,
            interval=interval,
            from_ts=from_ts,
            to_ts=to_ts,
            points=points,
        )

    async def get_efficiency_report(
        self,
        *,
        heating_system_id: uuid.UUID,
        from_ts: datetime,
        to_ts: datetime,
    ) -> EfficiencyReportResponse:
        system = await self._heating_systems.get(heating_system_id)
        if system is None:
            raise NotFoundError(f"Heizungsanlage {heating_system_id} nicht gefunden.")

        agg = await self._repo.get_efficiency_aggregates(
            heating_system_id=heating_system_id,
            from_ts=from_ts,
            to_ts=to_ts,
        )
        elapsed_hours = (to_ts - from_ts).total_seconds() / 3600.0
        runtime_hours = (
            (agg.active_samples / agg.sample_count) * elapsed_hours if agg.sample_count > 0 else 0.0
        )
        factor = EMISSION_FACTORS_KG_PER_KWH[system.system_type]
        estimated_co2_kg = agg.total_energy_kwh * factor

        return EfficiencyReportResponse(
            heating_system_id=heating_system_id,
            system_type=system.system_type.value,
            from_ts=from_ts,
            to_ts=to_ts,
            sample_count=agg.sample_count,
            avg_delta_t_c=round(agg.avg_delta_t_c, 2) if agg.avg_delta_t_c is not None else None,
            runtime_hours=round(runtime_hours, 2),
            total_energy_kwh=round(agg.total_energy_kwh, 3),
            emission_factor_kg_per_kwh=factor,
            estimated_co2_kg=round(estimated_co2_kg, 3),
        )
