import uuid
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.api.v1.analytics import get_analytics_service
from app.core.config import Settings
from app.main import create_app
from app.models.enums import SystemType
from app.models.heating_system import HeatingSystem
from app.repositories.analytics import EfficiencyAggregates
from app.schemas.analytics import TelemetryBucket, TelemetryInterval
from app.services.analytics import EMISSION_FACTORS_KG_PER_KWH, AnalyticsService

HEADERS = {"X-API-Key": "test-key"}


class FakeHeatingSystemLookup:
    def __init__(self, system: HeatingSystem | None) -> None:
        self._system = system

    async def get(self, system_id: uuid.UUID) -> HeatingSystem | None:
        if self._system is not None and self._system.id == system_id:
            return self._system
        return None


class FakeAnalyticsRepo:
    def __init__(
        self,
        buckets: list[TelemetryBucket] | None = None,
        aggregates: EfficiencyAggregates | None = None,
    ) -> None:
        self._buckets = buckets or []
        self._aggregates = aggregates or EfficiencyAggregates(
            sample_count=0, runtime_hours=0.0, avg_delta_t_c=None, total_energy_kwh=0.0
        )

    async def get_telemetry_series(
        self,
        *,
        heating_system_id: uuid.UUID,
        from_ts: datetime,
        to_ts: datetime,
        interval: TelemetryInterval,
    ) -> list[TelemetryBucket]:
        return self._buckets

    async def get_efficiency_aggregates(
        self,
        *,
        heating_system_id: uuid.UUID,
        from_ts: datetime,
        to_ts: datetime,
    ) -> EfficiencyAggregates:
        return self._aggregates


def _make_system(system_type: SystemType = SystemType.GAS) -> HeatingSystem:
    return HeatingSystem(
        id=uuid.uuid4(),
        building_id=uuid.uuid4(),
        name="Testkessel",
        system_type=system_type,
        nominal_power_kw=100.0,
        is_archived=False,
    )


def _make_client(
    system: HeatingSystem | None,
    buckets: list[TelemetryBucket] | None = None,
    aggregates: EfficiencyAggregates | None = None,
) -> TestClient:
    app = create_app(Settings(api_key=SecretStr("test-key")))
    service = AnalyticsService(
        FakeAnalyticsRepo(buckets=buckets, aggregates=aggregates),
        FakeHeatingSystemLookup(system),
    )
    app.dependency_overrides[get_analytics_service] = lambda: service
    return TestClient(app)


@pytest.mark.test_id("TC-020")
def test_telemetry_series_and_range_validation() -> None:
    system = _make_system()
    bucket = TelemetryBucket(
        bucket=datetime(2026, 12, 30, 12, 0, tzinfo=UTC),
        avg_flow_temp_c=55.0,
        avg_return_temp_c=42.0,
        avg_outdoor_temp_c=3.0,
        avg_pressure_bar=1.7,
        total_energy_kwh=6.5,
        active_ratio=0.75,
        sample_count=4,
    )
    client = _make_client(system, buckets=[bucket])

    resp = client.get(
        f"/api/v1/heating-systems/{system.id}/telemetry",
        headers=HEADERS,
        params={
            "from": "2026-12-30T12:00:00Z",
            "to": "2026-12-30T14:00:00Z",
            "interval": "1h",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["interval"] == "1h"
    assert len(body["points"]) == 1
    assert body["points"][0]["avg_flow_temp_c"] == 55.0

    # from >= to -> 422
    bad_range = client.get(
        f"/api/v1/heating-systems/{system.id}/telemetry",
        headers=HEADERS,
        params={"from": "2026-12-30T14:00:00Z", "to": "2026-12-30T12:00:00Z"},
    )
    assert bad_range.status_code == 422

    # Angaben ohne Zeitzone gelten als UTC, auch gemischt
    mixed = client.get(
        f"/api/v1/heating-systems/{system.id}/telemetry",
        headers=HEADERS,
        params={"from": "2026-12-30T12:00:00", "to": "2026-12-30T14:00:00Z"},
    )
    assert mixed.status_code == 200
    assert mixed.json()["from_ts"] == "2026-12-30T12:00:00Z"

    # unbekannte Anlage -> 404
    missing = client.get(
        f"/api/v1/heating-systems/{uuid.uuid4()}/telemetry",
        headers=HEADERS,
        params={"from": "2026-12-30T12:00:00Z", "to": "2026-12-30T14:00:00Z"},
    )
    assert missing.status_code == 404


@pytest.mark.test_id("TC-021")
@pytest.mark.parametrize("system_type", list(SystemType))
def test_efficiency_kpis_for_each_system_type(system_type: SystemType) -> None:
    system = _make_system(system_type)
    agg = EfficiencyAggregates(
        sample_count=4, runtime_hours=3.0, avg_delta_t_c=12.5, total_energy_kwh=100.0
    )
    client = _make_client(system, aggregates=agg)

    resp = client.get(
        f"/api/v1/heating-systems/{system.id}/efficiency",
        headers=HEADERS,
        params={"from": "2026-12-30T10:00:00Z", "to": "2026-12-30T14:00:00Z"},
    )
    assert resp.status_code == 200
    data = resp.json()
    expected_factor = EMISSION_FACTORS_KG_PER_KWH[system_type]
    assert data["system_type"] == system_type.value
    assert data["avg_delta_t_c"] == 12.5
    assert data["runtime_hours"] == 3.0
    assert data["total_energy_kwh"] == 100.0
    assert data["emission_factor_kg_per_kwh"] == expected_factor
    assert data["estimated_co2_kg"] == round(100.0 * expected_factor, 3)


@pytest.mark.test_id("TC-022")
def test_efficiency_handles_empty_telemetry() -> None:
    system = _make_system(SystemType.HEAT_PUMP)
    client = _make_client(system)

    resp = client.get(
        f"/api/v1/heating-systems/{system.id}/efficiency",
        headers=HEADERS,
        params={"from": "2026-12-30T10:00:00Z", "to": "2026-12-30T12:00:00Z"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["sample_count"] == 0
    assert data["avg_delta_t_c"] is None
    assert data["runtime_hours"] == 0.0
    assert data["estimated_co2_kg"] == 0.0
