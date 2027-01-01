import uuid
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.config import Settings
from app.db.session import create_session_factory
from app.main import create_app
from app.models.building import Building
from app.models.enums import GatewayStatus, SystemType
from app.models.gateway import Gateway
from app.models.heating_system import HeatingSystem
from app.models.telemetry import Telemetry


@pytest.mark.test_id("TC-023")
@pytest.mark.anyio
async def test_analytics_time_bucket_and_efficiency_against_timescaledb() -> None:
    """Integrationstest für time_bucket und Effizienz-KPIs gegen TimescaleDB."""
    settings = Settings()
    engine = create_async_engine(settings.database_url)
    try:
        async with engine.connect():
            pass
    except Exception:
        await engine.dispose()
        pytest.skip("TimescaleDB ist lokal nicht erreichbar.")

    session_factory = create_session_factory(engine)
    building_id = uuid.uuid4()
    system_id = uuid.uuid4()
    gateway_id = uuid.uuid4()
    headers = {"X-API-Key": settings.api_key.get_secret_value()}

    try:
        async with session_factory() as session:
            session.add(
                Building(
                    id=building_id,
                    name="Analyse-Testgebäude",
                    address="Analyseweg 1",
                    city="Alzenau",
                    postal_code="63755",
                )
            )
            session.add(
                HeatingSystem(
                    id=system_id,
                    building_id=building_id,
                    name="Gaskessel Analyse",
                    system_type=SystemType.GAS,
                    nominal_power_kw=120.0,
                )
            )
            session.add(
                Gateway(
                    id=gateway_id,
                    heating_system_id=system_id,
                    serial_number=f"GW-AN-{uuid.uuid4().hex[:8]}",
                    status=GatewayStatus.ONLINE,
                    firmware_version="1.0.0",
                )
            )
            await session.flush()
            session.add_all(
                [
                    Telemetry(
                        heating_system_id=system_id,
                        gateway_id=gateway_id,
                        timestamp=datetime(2026, 12, 30, 10, 10, tzinfo=UTC),
                        flow_temp_c=60.0,
                        return_temp_c=45.0,
                        outdoor_temp_c=2.0,
                        pressure_bar=1.8,
                        energy_kwh=5.0,
                        is_active=True,
                    ),
                    Telemetry(
                        heating_system_id=system_id,
                        gateway_id=gateway_id,
                        timestamp=datetime(2026, 12, 30, 10, 22, tzinfo=UTC),
                        flow_temp_c=50.0,
                        return_temp_c=45.0,
                        outdoor_temp_c=2.0,
                        pressure_bar=1.8,
                        energy_kwh=5.0,
                        is_active=False,
                    ),
                    # Genau auf der Obergrenze: zählt erst zum nächsten Zeitraum.
                    Telemetry(
                        heating_system_id=system_id,
                        gateway_id=gateway_id,
                        timestamp=datetime(2026, 12, 30, 11, 0, tzinfo=UTC),
                        flow_temp_c=90.0,
                        return_temp_c=45.0,
                        outdoor_temp_c=2.0,
                        pressure_bar=1.8,
                        energy_kwh=7.0,
                        is_active=True,
                    ),
                ]
            )
            await session.commit()

        with TestClient(create_app(settings)) as client:
            series = client.get(
                f"/api/v1/heating-systems/{system_id}/telemetry",
                headers=headers,
                params={
                    "from": "2026-12-30T10:00:00Z",
                    "to": "2026-12-30T11:00:00Z",
                    "interval": "1h",
                },
            )
            assert series.status_code == 200
            points = series.json()["points"]
            assert len(points) == 1
            assert points[0]["avg_flow_temp_c"] == 55.0
            assert points[0]["total_energy_kwh"] == 10.0
            assert points[0]["sample_count"] == 2

            eff = client.get(
                f"/api/v1/heating-systems/{system_id}/efficiency",
                headers=headers,
                params={"from": "2026-12-30T10:00:00Z", "to": "2026-12-30T11:00:00Z"},
            )
            assert eff.status_code == 200
            data = eff.json()
            assert data["avg_delta_t_c"] == 10.0
            # Aktiv von 10:10 bis 10:22; Zeiten ohne Messwerte zählen nicht.
            assert data["runtime_hours"] == 0.2
            assert data["total_energy_kwh"] == 10.0
            assert data["estimated_co2_kg"] == 2.01

            # Ein einzelner Messwert ohne Nachfolger ergibt keine Laufzeit.
            next_hour = client.get(
                f"/api/v1/heating-systems/{system_id}/efficiency",
                headers=headers,
                params={"from": "2026-12-30T11:00:00Z", "to": "2026-12-30T12:00:00Z"},
            ).json()
            assert next_hour["total_energy_kwh"] == 7.0
            assert next_hour["runtime_hours"] == 0.0
    finally:
        async with engine.begin() as conn:
            await conn.execute(delete(Building).where(Building.id == building_id))
        await engine.dispose()
