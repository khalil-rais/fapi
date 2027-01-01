import asyncio
import random
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.models import AlertStatus
from app.mqtt.client import MqttClient, PublishResult
from client.simulator import Simulator
from client.store import GATEWAYS, EntityStore
from tests.test_alerts_integration import Plant, plant
from tests.test_commands_integration import fake_gateway

__all__ = ["fake_gateway", "plant"]


@pytest.mark.test_id("TC-052")
@pytest.mark.anyio
@pytest.mark.usefixtures("fake_gateway")  # überspringt den Test ohne Mosquitto
async def test_simulated_pressure_drop_opens_and_resolves_alert(
    plant: Plant, tmp_path: Path
) -> None:
    store = EntityStore(tmp_path)
    store.seed()
    gateway = store.find(GATEWAYS, "gateway-gaskessel")
    assert gateway is not None
    gateway.update_status(backend_id=plant.gateway_id)

    settings = Settings()
    mqtt_client = MqttClient(settings.mqtt_host, settings.mqtt_port)
    mqtt_client.start()
    try:
        with TestClient(create_app(settings)) as client:
            for _ in range(100):
                if mqtt_client.is_connected() and client.get("/ready").status_code == 200:
                    break
                await asyncio.sleep(0.05)
            assert await mqtt_client.publish("test", b"") is PublishResult.CONFIRMED

            # Zeitraffer: eine Störung (120 s) samt Erholung in Schritten von 10 Sekunden
            simulator = Simulator(
                store,
                mqtt_client,
                timezone=ZoneInfo("Europe/Berlin"),
                fault_interval_s=240,
                rng=random.Random(1),
            )
            start = datetime.now(UTC) - timedelta(minutes=10)
            opened = False
            for index in range(60):
                await simulator.tick(start + timedelta(seconds=10 * index))
                await asyncio.sleep(0.02)
                alerts = await plant.alerts("low_pressure")
                opened = opened or any(a.status == AlertStatus.ACTIVE for a in alerts)
                if alerts and alerts[-1].status == AlertStatus.RESOLVED:
                    break
            assert opened
            assert [alert.status for alert in alerts] == [AlertStatus.RESOLVED]
    finally:
        mqtt_client.stop()
