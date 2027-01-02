import json
import uuid
from datetime import datetime
from typing import Any

import pytest
from pydantic import TypeAdapter, ValidationError

from app.models import Command, CommandStatus, CommandType, Gateway, HeatingSystem
from app.mqtt.client import MqttClient, PublishResult
from app.schemas.command import CommandCreate
from app.services.command import CommandAckService, CommandService
from app.services.exceptions import ConflictError, NotFoundError, ServiceUnavailableError

ADAPTER: TypeAdapter[CommandCreate] = TypeAdapter(CommandCreate)
SETBACK = {"enabled": True, "start_time": "22:00", "end_time": "05:30", "reduction_k": 8}


def _request(
    command_type: str = "set_flow_temperature",
    parameters: dict[str, Any] | None = None,
    **extra: Any,
) -> CommandCreate:
    return ADAPTER.validate_python(
        {
            "command_type": command_type,
            "parameters": parameters or {"target_flow_temp_c": 50},
            "issued_by": "test",
            **extra,
        }
    )


class FakeCommands:
    def __init__(self) -> None:
        self.rows: dict[uuid.UUID, Command] = {}

    async def create(self, command: Command) -> None:
        command.status = CommandStatus.PENDING
        self.rows[command.id] = command

    async def get(self, command_id: uuid.UUID) -> Command | None:
        return self.rows.get(command_id)

    async def mark_sent(self, command_id: uuid.UUID, at: datetime) -> None:
        self.rows[command_id].status = CommandStatus.SENT
        self.rows[command_id].sent_at = at

    async def mark_unsent(self, command_id: uuid.UUID, error: str) -> None:
        self.rows[command_id].status = CommandStatus.FAILED
        self.rows[command_id].error_message = error

    async def record_ack(
        self,
        *,
        gateway_id: uuid.UUID,
        command_id: uuid.UUID,
        status: CommandStatus,
        error: str | None,
        at: datetime,
    ) -> bool:
        raise AssertionError("Ungültige Antworten dürfen das Repository nicht erreichen")

    async def list(
        self,
        *,
        limit: int,
        offset: int,
        heating_system_id: uuid.UUID | None = None,
        gateway_id: uuid.UUID | None = None,
        status: CommandStatus | None = None,
        command_type: CommandType | None = None,
    ) -> tuple[list[Command], int]:
        return [*self.rows.values()], len(self.rows)


class FakeSystems:
    def __init__(self, system: HeatingSystem) -> None:
        self.system = system

    async def get(self, system_id: uuid.UUID) -> HeatingSystem | None:
        return self.system if self.system.id == system_id else None


class FakeGateways:
    def __init__(self, gateways: list[Gateway]) -> None:
        self.gateways = gateways

    async def get(self, gateway_id: uuid.UUID) -> Gateway | None:
        return next((g for g in self.gateways if g.id == gateway_id), None)

    async def list(
        self,
        *,
        limit: int,
        offset: int,
        heating_system_id: uuid.UUID | None = None,
        is_archived: bool | None = None,
    ) -> tuple[list[Gateway], int]:
        return self.gateways[offset : offset + limit], len(self.gateways)


class FakePublisher:
    def __init__(self, result: PublishResult) -> None:
        self.result = result
        self.messages: list[tuple[str, dict[str, Any]]] = []

    async def publish(self, topic: str, payload: bytes) -> PublishResult:
        self.messages.append((topic, json.loads(payload)))
        return self.result


class Setup:
    def __init__(
        self, result: PublishResult = PublishResult.CONFIRMED, gateway_count: int = 1
    ) -> None:
        self.system = HeatingSystem(id=uuid.uuid4(), is_archived=False)
        self.gateways = [
            Gateway(id=uuid.uuid4(), heating_system_id=self.system.id) for _ in range(gateway_count)
        ]
        self.repo = FakeCommands()
        self.publisher = FakePublisher(result)
        self.service = CommandService(
            self.repo, FakeSystems(self.system), FakeGateways(self.gateways), self.publisher
        )


@pytest.mark.test_id("TC-033")
@pytest.mark.parametrize(
    ("command_type", "parameters"),
    [
        ("set_flow_temperature", {"target_flow_temp_c": 19.9}),
        ("set_flow_temperature", {"target_flow_temp_c": float("nan")}),
        ("set_flow_temperature", {"target_flow_temp_c": 50, "typo": 1}),
        ("set_night_setback", {"enabled": True}),
        ("set_night_setback", SETBACK | {"start_time": "24:00"}),
        ("set_night_setback", SETBACK | {"end_time": "22:00"}),
        ("set_night_setback", SETBACK | {"enabled": False}),
        ("reboot", {"target_flow_temp_c": 50}),
    ],
    ids=[
        "too-low",
        "nan",
        "unknown-field",
        "no-schedule",
        "bad-time",
        "empty-window",
        "disabled-with-schedule",
        "unknown-type",
    ],
)
def test_invalid_commands_are_rejected(command_type: str, parameters: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        _request(command_type, parameters)


@pytest.mark.test_id("TC-034")
@pytest.mark.anyio
async def test_command_is_logged_and_published() -> None:
    setup = Setup()
    command = await setup.service.send(setup.system.id, _request("set_night_setback", SETBACK))
    assert command.status == CommandStatus.SENT
    assert command.issued_by == "test"
    [(topic, message)] = setup.publisher.messages
    assert topic == f"gateways/{setup.gateways[0].id}/commands"
    assert message["command_id"] == str(command.id)
    assert message["command_type"] == "set_night_setback"
    assert message["parameters"] == SETBACK


@pytest.mark.test_id("TC-035")
@pytest.mark.anyio
async def test_publish_problems_are_visible_in_audit_log() -> None:
    offline = Setup(PublishResult.REJECTED)
    with pytest.raises(ServiceUnavailableError):
        await offline.service.send(offline.system.id, _request())
    [failed] = offline.repo.rows.values()
    assert failed.status == CommandStatus.FAILED
    assert failed.error_message

    unclear = Setup(PublishResult.UNCONFIRMED)
    command = await unclear.service.send(unclear.system.id, _request())
    assert command.status == CommandStatus.PENDING

    # Ohne Verbindung darf paho den Befehl nicht für später puffern.
    assert await MqttClient("localhost", 1).publish("t", b"") is PublishResult.REJECTED


@pytest.mark.test_id("TC-036")
@pytest.mark.anyio
async def test_target_gateway_must_be_unambiguous() -> None:
    several = Setup(gateway_count=2)
    with pytest.raises(ConflictError):
        await several.service.send(several.system.id, _request())
    chosen = several.gateways[1].id
    command = await several.service.send(several.system.id, _request(gateway_id=chosen))
    assert command.gateway_id == chosen

    with pytest.raises(NotFoundError):
        await several.service.send(several.system.id, _request(gateway_id=uuid.uuid4()))
    with pytest.raises(NotFoundError):
        await several.service.send(uuid.uuid4(), _request())

    without = Setup(gateway_count=0)
    with pytest.raises(ConflictError):
        await without.service.send(without.system.id, _request())

    archived = Setup()
    archived.system.is_archived = True
    with pytest.raises(ConflictError):
        await archived.service.send(archived.system.id, _request())
    assert archived.publisher.messages == []


@pytest.mark.test_id("TC-037")
@pytest.mark.anyio
async def test_malformed_acks_are_rejected() -> None:
    service = CommandAckService(FakeCommands())
    topic = f"gateways/{uuid.uuid4()}/commands/ack"
    valid = json.dumps({"command_id": str(uuid.uuid4()), "status": "acknowledged"}).encode()
    assert await service.handle_mqtt_message("gateways/kaputt/commands/ack", valid) is False
    assert await service.handle_mqtt_message(topic, b"{kaputt") is False
    assert await service.handle_mqtt_message(topic, b"\xff") is False
    pending = valid.replace(b"acknowledged", b"pending")
    assert await service.handle_mqtt_message(topic, pending) is False
