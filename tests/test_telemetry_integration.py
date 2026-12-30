import json
import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import delete, func, select, text
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.config import Settings
from app.db.session import create_session_factory
from app.models.building import Building
from app.models.enums import GatewayStatus, SystemType
from app.models.gateway import Gateway
from app.models.heating_system import HeatingSystem
from app.models.telemetry import Telemetry
from app.repositories.telemetry import TelemetryRepository
from app.services.telemetry import TelemetryService


@pytest.mark.test_id("TC-019")
@pytest.mark.anyio
async def test_telemetry_hypertable_and_idempotent_ingestion() -> None:
    """Integrationstest gegen TimescaleDB (wird übersprungen, falls DB offline)."""
    settings = Settings()
    engine = create_async_engine(settings.database_url)
    try:
        async with engine.connect() as conn:
            ht = await conn.scalar(
                text(
                    "SELECT hypertable_name FROM timescaledb_information.hypertables "
                    "WHERE hypertable_name = 'telemetry'"
                )
            )
            assert ht == "telemetry"
    except Exception:
        await engine.dispose()
        pytest.skip("TimescaleDB oder Telemetrie-Hypertable ist lokal nicht verfügbar.")

    session_factory = create_session_factory(engine)
    building_id = uuid.uuid4()
    system_id = uuid.uuid4()
    gateway_id = uuid.uuid4()

    try:
        async with session_factory() as session:
            session.add(
                Building(
                    id=building_id,
                    name="Telemetrie-Testgebäude",
                    address="Sensorweg 1",
                    city="Alzenau",
                    postal_code="63755",
                )
            )
            session.add(
                HeatingSystem(
                    id=system_id,
                    building_id=building_id,
                    name="Testkessel",
                    system_type=SystemType.GAS,
                    nominal_power_kw=100.0,
                )
            )
            session.add(
                Gateway(
                    id=gateway_id,
                    heating_system_id=system_id,
                    serial_number=f"GW-TEL-{uuid.uuid4().hex[:8]}",
                    status=GatewayStatus.OFFLINE,
                    firmware_version="1.0.0",
                )
            )
            await session.commit()

        ts = datetime(2026, 12, 30, 15, 30, 0, tzinfo=UTC)
        payload = json.dumps(
            {
                "timestamp": ts.isoformat(),
                "flow_temp_c": 58.0,
                "return_temp_c": 44.0,
                "outdoor_temp_c": 2.0,
                "pressure_bar": 1.8,
                "energy_kwh": 3.1,
                "is_active": True,
            }
        ).encode("utf-8")
        topic = f"gateways/{gateway_id}/telemetry"

        async with session_factory() as session:
            service = TelemetryService(TelemetryRepository(session))
            assert await service.ingest_mqtt_message(topic, payload) is True
            assert await service.ingest_mqtt_message(topic, payload) is False

        async with session_factory() as session:
            count = await session.scalar(
                select(func.count())
                .select_from(Telemetry)
                .where(Telemetry.heating_system_id == system_id)
            )
            gw = await session.get(Gateway, gateway_id)
            assert count == 1
            assert gw is not None
            assert gw.status == GatewayStatus.ONLINE
            assert gw.last_seen_at == ts
    finally:
        async with engine.begin() as conn:
            await conn.execute(delete(Building).where(Building.id == building_id))
        await engine.dispose()
