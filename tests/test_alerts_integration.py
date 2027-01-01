import asyncio
import json
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import Settings
from app.db.session import create_session_factory
from app.main import create_app
from app.models import Alert, AlertStatus, Building, Gateway, GatewayStatus, HeatingSystem
from app.models.enums import SystemType
from app.repositories.alert import AlertRepository
from app.repositories.telemetry import TelemetryRepository
from app.services.alert import AlertService
from app.services.telemetry import TelemetryService

pytestmark = pytest.mark.anyio

START = datetime.now(UTC) - timedelta(hours=1)
TIMEOUT = timedelta(minutes=5)


@dataclass
class Plant:
    sessions: async_sessionmaker[AsyncSession]
    system_id: uuid.UUID
    gateway_id: uuid.UUID

    async def send(
        self, minute: float, *, pressure: float = 1.6, flow: float = 55.0, active: bool = True
    ) -> None:
        payload = {
            "timestamp": (START + timedelta(minutes=minute)).isoformat(),
            "flow_temp_c": flow,
            "return_temp_c": 40.0,
            "outdoor_temp_c": 3.0,
            "pressure_bar": pressure,
            "energy_kwh": 1.0,
            "is_active": active,
        }
        async with self.sessions() as session:
            service = TelemetryService(
                TelemetryRepository(session), AlertService(AlertRepository(session))
            )
            topic = f"gateways/{self.gateway_id}/telemetry"
            assert await service.ingest_mqtt_message(topic, json.dumps(payload).encode())

    async def alerts(self, rule: str) -> list[Alert]:
        async with self.sessions() as session:
            stmt = (
                select(Alert)
                .where(Alert.heating_system_id == self.system_id, Alert.rule_code == rule)
                .order_by(Alert.triggered_at)
            )
            return list((await session.scalars(stmt)).all())

    async def check_gateways(self, last_seen_at: datetime) -> GatewayStatus:
        async with self.sessions() as session:
            await session.execute(
                update(Gateway)
                .where(Gateway.id == self.gateway_id)
                .values(last_seen_at=last_seen_at, status=GatewayStatus.ONLINE)
            )
            await session.commit()
            await AlertService(AlertRepository(session)).check_gateways(datetime.now(UTC), TIMEOUT)
        async with self.sessions() as session:
            gateway = await session.get_one(Gateway, self.gateway_id)
            return gateway.status


@pytest.fixture
async def plant() -> AsyncIterator[Plant]:
    engine = create_async_engine(Settings().database_url)
    try:
        async with engine.connect():
            pass
    except Exception:
        await engine.dispose()
        pytest.skip("TimescaleDB ist lokal nicht erreichbar.")

    building = Building(
        id=uuid.uuid4(), name="Alarm-Test", address="Weg 1", city="Alzenau", postal_code="63755"
    )
    system = HeatingSystem(
        id=uuid.uuid4(),
        building=building,
        name="Kessel",
        system_type=SystemType.GAS,
        nominal_power_kw=50.0,
        target_flow_temp_c=55.0,
    )
    gateway = Gateway(
        id=uuid.uuid4(),
        heating_system=system,
        serial_number=f"GW-AL-{uuid.uuid4().hex[:8]}",
        firmware_version="1.0.0",
    )
    sessions = create_session_factory(engine)
    async with sessions() as session:
        session.add(gateway)
        await session.commit()
    try:
        yield Plant(sessions, system.id, gateway.id)
    finally:
        async with engine.begin() as connection:
            await connection.execute(delete(Building).where(Building.id == building.id))
        await engine.dispose()


@pytest.mark.test_id("TC-028")
async def test_low_pressure_alert_lifecycle(plant: Plant) -> None:
    await plant.send(1, pressure=0.8)
    await plant.send(2, pressure=0.7)
    [alert] = await plant.alerts("low_pressure")
    assert alert.status == AlertStatus.ACTIVE
    assert alert.triggered_at == START + timedelta(minutes=1)

    # Ein nachgelieferter älterer Normalwert löst den Alarm nicht auf.
    await plant.send(1.5, pressure=1.6)
    [alert] = await plant.alerts("low_pressure")
    assert alert.status == AlertStatus.ACTIVE

    await plant.send(3, pressure=1.6)
    [alert] = await plant.alerts("low_pressure")
    assert alert.status == AlertStatus.RESOLVED
    assert alert.resolved_at == START + timedelta(minutes=3)

    # Eine erneute Störung erzeugt einen neuen Alarm.
    await plant.send(4, pressure=0.8)
    assert [a.status for a in await plant.alerts("low_pressure")] == ["resolved", "active"]


@pytest.mark.test_id("TC-029")
async def test_concurrent_faults_open_a_single_alert(plant: Plant) -> None:
    await asyncio.gather(*(plant.send(minute, pressure=0.5) for minute in range(1, 9)))
    assert len(await plant.alerts("low_pressure")) == 1


@pytest.mark.test_id("TC-030")
async def test_flow_temp_alert_needs_uninterrupted_violation(plant: Plant) -> None:
    await plant.send(0, flow=30.0)
    await plant.send(10, flow=30.0, active=False)
    await plant.send(11, flow=30.0)
    await plant.send(20, flow=35.0)
    assert await plant.alerts("flow_temp_below_target") == []

    await plant.send(26, flow=35.0)
    [alert] = await plant.alerts("flow_temp_below_target")
    assert alert.status == AlertStatus.ACTIVE

    # Ausgeschaltet ist keine Aussage möglich, erst ein erreichter Sollwert löst auf.
    await plant.send(27, flow=30.0, active=False)
    [alert] = await plant.alerts("flow_temp_below_target")
    assert alert.status == AlertStatus.ACTIVE
    await plant.send(28, flow=54.0)
    [alert] = await plant.alerts("flow_temp_below_target")
    assert alert.status == AlertStatus.RESOLVED


@pytest.mark.test_id("TC-031")
async def test_gateway_timeout_lifecycle(plant: Plant) -> None:
    stale = datetime.now(UTC) - timedelta(minutes=10)
    assert await plant.check_gateways(stale) == GatewayStatus.OFFLINE
    assert await plant.check_gateways(stale) == GatewayStatus.OFFLINE
    [alert] = await plant.alerts("gateway_timeout")
    assert alert.status == AlertStatus.ACTIVE
    assert alert.gateway_id == plant.gateway_id

    assert await plant.check_gateways(datetime.now(UTC)) == GatewayStatus.ONLINE
    [alert] = await plant.alerts("gateway_timeout")
    assert alert.status == AlertStatus.RESOLVED


@pytest.mark.test_id("TC-032")
async def test_alert_api_list_and_acknowledge(plant: Plant) -> None:
    await plant.send(1, pressure=0.8)
    settings = Settings()
    headers = {"X-API-Key": settings.api_key.get_secret_value()}
    with TestClient(create_app(settings), headers=headers) as client:
        params = {"heating_system_id": str(plant.system_id), "status": "active"}
        page = client.get("/api/v1/alerts", params=params).json()
        assert page["total"] == 1
        assert page["items"][0]["severity"] == "critical"
        url = f"/api/v1/alerts/{page['items'][0]['id']}"

        first = client.post(f"{url}/acknowledge")
        assert first.status_code == 200
        assert first.json()["status"] == "acknowledged"
        assert client.post(f"{url}/acknowledge").json() == first.json()
        assert client.get("/api/v1/alerts", params=params).json()["total"] == 0

        # Ein bestätigter Alarm gilt weiter als offen: kein Duplikat, aber automatische Auflösung.
        await plant.send(2, pressure=0.8)
        assert len(await plant.alerts("low_pressure")) == 1
        await plant.send(3, pressure=1.6)
        resolved = client.get(url).json()
        assert resolved["status"] == "resolved"
        assert resolved["acknowledged_at"] == first.json()["acknowledged_at"]
        assert client.post(f"{url}/acknowledge").status_code == 409
        assert client.post(f"/api/v1/alerts/{uuid.uuid4()}/acknowledge").status_code == 404


@pytest.mark.test_id("TC-064")
async def test_archived_gateway_is_retired(plant: Plant) -> None:
    stale = datetime.now(UTC) - timedelta(minutes=10)
    await plant.check_gateways(stale)
    settings = Settings()
    headers = {"X-API-Key": settings.api_key.get_secret_value()}
    with TestClient(create_app(settings), headers=headers) as client:
        url = f"/api/v1/gateways/{plant.gateway_id}"
        serial = client.get(url).json()["serial_number"]
        archived = client.post(f"{url}/archive").json()
        assert archived["is_archived"] is True
        assert archived["status"] == "offline"

        # Der Ausfallalarm löst sich auf und entsteht nicht neu.
        await plant.check_gateways(stale)
        await plant.check_gateways(stale)
        assert [a.status for a in await plant.alerts("gateway_timeout")] == ["resolved"]

        command = {
            "command_type": "set_flow_temperature",
            "parameters": {"target_flow_temp_c": 50},
            "issued_by": "test",
        }
        commands_url = f"/api/v1/heating-systems/{plant.system_id}/commands"
        assert client.post(commands_url, json=command).status_code == 409
        explicit = command | {"gateway_id": str(plant.gateway_id)}
        assert client.post(commands_url, json=explicit).status_code == 409

        # Dasselbe Gerät lässt sich erneut anlegen, aber nur einmal.
        body = {
            "heating_system_id": str(plant.system_id),
            "serial_number": serial,
            "firmware_version": "1.0.0",
        }
        assert client.post("/api/v1/gateways", json=body).status_code == 201
        assert client.post("/api/v1/gateways", json=body).status_code == 409
        params = {"heating_system_id": str(plant.system_id), "is_archived": "false"}
        assert client.get("/api/v1/gateways", params=params).json()["total"] == 1

    async with plant.sessions() as session:
        service = TelemetryService(
            TelemetryRepository(session), AlertService(AlertRepository(session))
        )
        payload = {
            "timestamp": datetime.now(UTC).isoformat(),
            "flow_temp_c": 50.0,
            "return_temp_c": 40.0,
            "outdoor_temp_c": 3.0,
            "pressure_bar": 1.6,
            "energy_kwh": 1.0,
            "is_active": True,
        }
        topic = f"gateways/{plant.gateway_id}/telemetry"
        assert not await service.ingest_mqtt_message(topic, json.dumps(payload).encode())
