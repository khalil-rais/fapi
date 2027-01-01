import json
import queue
import socket
import time
import uuid
from collections.abc import Iterator
from datetime import timedelta
from typing import Any

import paho.mqtt.client as mqtt
import pytest
from fastapi.testclient import TestClient
from paho.mqtt.enums import CallbackAPIVersion

from app.core.config import Settings
from app.db.base import utc_now
from app.main import create_app
from app.models import Command, CommandStatus, CommandType, HeatingSystem
from app.repositories.command import CommandRepository
from tests.test_alerts_integration import START, Plant, plant

__all__ = ["plant"]

pytestmark = pytest.mark.anyio


async def _add_command(plant: Plant, minute: float, target: float) -> uuid.UUID:
    command = Command(
        id=uuid.uuid4(),
        heating_system_id=plant.system_id,
        gateway_id=plant.gateway_id,
        command_type=CommandType.SET_FLOW_TEMPERATURE,
        payload={"target_flow_temp_c": target},
        created_at=START + timedelta(minutes=minute),
    )
    async with plant.sessions() as session:
        await CommandRepository(session).create(command)
    return command.id


async def _ack(
    plant: Plant,
    command_id: uuid.UUID,
    minute: float,
    status: CommandStatus = CommandStatus.ACKNOWLEDGED,
    gateway_id: uuid.UUID | None = None,
) -> bool:
    async with plant.sessions() as session:
        return await CommandRepository(session).record_ack(
            gateway_id=gateway_id or plant.gateway_id,
            command_id=command_id,
            status=status,
            error=None,
            at=START + timedelta(minutes=minute),
        )


async def _target(plant: Plant) -> float | None:
    async with plant.sessions() as session:
        return (await session.get_one(HeatingSystem, plant.system_id)).target_flow_temp_c


@pytest.mark.test_id("TC-038")
async def test_ack_transitions_and_target_update(plant: Plant) -> None:
    older = await _add_command(plant, 1, 60.0)
    newer = await _add_command(plant, 2, 65.0)
    rejected = await _add_command(plant, 3, 70.0)

    assert await _ack(plant, newer, 4, gateway_id=uuid.uuid4()) is False
    assert await _target(plant) == 55.0
    assert await _ack(plant, newer, 4) is True
    assert await _target(plant) == 65.0

    # Verspätete Bestätigung und Ablehnung ändern den Sollwert nicht.
    assert await _ack(plant, older, 5) is True
    assert await _ack(plant, rejected, 6, CommandStatus.FAILED) is True
    assert await _target(plant) == 65.0

    # Die erste Antwort zählt, und ein spätes mark_sent stuft den Status nicht zurück.
    assert await _ack(plant, newer, 7, CommandStatus.FAILED) is False
    async with plant.sessions() as session:
        repo = CommandRepository(session)
        await repo.mark_sent(newer, utc_now())
        command = await repo.get(newer)
        assert command is not None
        assert command.status == CommandStatus.ACKNOWLEDGED
        assert command.sent_at is not None


@pytest.mark.test_id("TC-039")
async def test_raised_target_restarts_flow_temp_grace(plant: Plant) -> None:
    for minute in (0, 10, 20):
        await plant.send(minute, flow=54.0)
    assert await _ack(plant, await _add_command(plant, 20, 70.0), 21)

    await plant.send(22, flow=55.0)
    await plant.send(30, flow=58.0)
    assert await plant.alerts("flow_temp_below_target") == []
    await plant.send(38, flow=58.0)
    assert len(await plant.alerts("flow_temp_below_target")) == 1


@pytest.fixture
def fake_gateway(plant: Plant) -> Iterator[tuple[mqtt.Client, "queue.Queue[dict[str, Any]]"]]:
    settings = Settings()
    try:
        socket.create_connection((settings.mqtt_host, settings.mqtt_port), timeout=1).close()
    except OSError:
        pytest.skip("Mosquitto ist lokal nicht erreichbar.")
    received: queue.Queue[dict[str, Any]] = queue.Queue()
    subscribed: queue.Queue[bool] = queue.Queue()
    client = mqtt.Client(CallbackAPIVersion.VERSION2)
    client.on_message = lambda _c, _u, message: received.put(json.loads(message.payload))
    client.on_subscribe = lambda *_args: subscribed.put(True)
    client.connect(settings.mqtt_host, settings.mqtt_port)
    client.subscribe(f"gateways/{plant.gateway_id}/commands", qos=1)
    client.loop_start()
    try:
        subscribed.get(timeout=5)
        yield client, received
    finally:
        client.disconnect()
        client.loop_stop()


def _wait_for(client: TestClient, url: str, status: str) -> dict[str, Any]:
    deadline = time.monotonic() + 5
    while True:
        body: dict[str, Any] = client.get(url).json()
        if body.get("status") == status or time.monotonic() > deadline:
            return body
        time.sleep(0.05)


@pytest.mark.test_id("TC-040")
async def test_command_roundtrip_over_broker(
    plant: Plant, fake_gateway: tuple[mqtt.Client, "queue.Queue[dict[str, Any]]"]
) -> None:
    gateway, received = fake_gateway
    settings = Settings()
    headers = {"X-API-Key": settings.api_key.get_secret_value()}
    url = f"/api/v1/heating-systems/{plant.system_id}/commands"
    body: dict[str, Any] = {
        "command_type": "set_flow_temperature",
        "parameters": {"target_flow_temp_c": 48.5},
        "issued_by": "betreiber",
    }
    with TestClient(create_app(settings), headers=headers) as client:
        _wait_for(client, "/ready", "ready")

        for answer, error in (("acknowledged", None), ("failed", "Ventil blockiert")):
            response = client.post(url, json=body)
            assert response.status_code == 201
            assert response.json()["status"] == "sent"
            message = received.get(timeout=5)
            assert message["command_id"] == response.json()["id"]
            assert message["parameters"] == {"target_flow_temp_c": 48.5}

            ack = {"command_id": message["command_id"], "status": answer, "error_message": error}
            gateway.publish(f"gateways/{plant.gateway_id}/commands/ack", json.dumps(ack), qos=1)
            result = _wait_for(client, f"/api/v1/commands/{message['command_id']}", answer)
            assert result["status"] == answer
            assert result["error_message"] == error
            assert result["acknowledged_at"] is not None

        assert await _target(plant) == 48.5
        params = {"heating_system_id": str(plant.system_id)}
        log = client.get("/api/v1/commands", params=params).json()
        assert [item["status"] for item in log["items"]] == ["failed", "acknowledged"]
        assert log["items"][0]["issued_by"] == "betreiber"
        assert (
            client.get("/api/v1/commands", params=params | {"status": "failed"}).json()["total"]
            == 1
        )
        assert client.post(url, json=body | {"parameters": {}}).status_code == 422
        assert client.get(f"/api/v1/commands/{uuid.uuid4()}").status_code == 404
