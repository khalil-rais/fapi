import json
import logging
import uuid
from datetime import datetime
from typing import Protocol

from pydantic import ValidationError

from app.db.base import utc_now
from app.models.command import Command
from app.models.enums import CommandStatus, CommandType
from app.models.gateway import Gateway
from app.models.heating_system import HeatingSystem
from app.mqtt.client import PublishResult
from app.schemas.command import CommandAck, CommandCreate, CommandMessage
from app.services.exceptions import ConflictError, NotFoundError, ServiceUnavailableError
from app.services.telemetry import parse_gateway_id

logger = logging.getLogger(__name__)


class CommandRepo(Protocol):
    async def create(self, command: Command) -> None: ...
    async def get(self, command_id: uuid.UUID) -> Command | None: ...
    async def mark_sent(self, command_id: uuid.UUID, at: datetime) -> None: ...
    async def mark_unsent(self, command_id: uuid.UUID, error: str) -> None: ...
    async def record_ack(
        self,
        *,
        gateway_id: uuid.UUID,
        command_id: uuid.UUID,
        status: CommandStatus,
        error: str | None,
        at: datetime,
    ) -> bool: ...
    async def list(
        self,
        *,
        limit: int,
        offset: int,
        heating_system_id: uuid.UUID | None = None,
        gateway_id: uuid.UUID | None = None,
        status: CommandStatus | None = None,
        command_type: CommandType | None = None,
    ) -> tuple[list[Command], int]: ...


class HeatingSystemLookup(Protocol):
    async def get(self, system_id: uuid.UUID) -> HeatingSystem | None: ...


class GatewayLookup(Protocol):
    async def get(self, gateway_id: uuid.UUID) -> Gateway | None: ...
    async def list(
        self,
        *,
        limit: int,
        offset: int,
        heating_system_id: uuid.UUID | None = None,
        is_archived: bool | None = None,
    ) -> tuple[list[Gateway], int]: ...


class Publisher(Protocol):
    async def publish(self, topic: str, payload: bytes) -> PublishResult: ...


class CommandService:
    def __init__(
        self,
        repo: CommandRepo,
        heating_systems: HeatingSystemLookup,
        gateways: GatewayLookup,
        publisher: Publisher,
    ) -> None:
        self._repo = repo
        self._heating_systems = heating_systems
        self._gateways = gateways
        self._publisher = publisher

    async def send(self, system_id: uuid.UUID, request: CommandCreate) -> Command:
        system = await self._heating_systems.get(system_id)
        if system is None:
            raise NotFoundError(f"Heizungsanlage {system_id} nicht gefunden.")
        if system.is_archived:
            raise ConflictError(f"Heizungsanlage {system_id} ist archiviert.")
        gateway_id = await self._select_gateway(system_id, request.gateway_id)

        message = CommandMessage(
            command_id=uuid.uuid4(),
            command_type=request.command_type,
            parameters=request.parameters.model_dump(exclude_none=True),
            issued_at=utc_now(),
        )
        # Erst protokollieren, dann senden: Kein Befehl verlässt das System ohne Audit-Eintrag.
        await self._repo.create(
            Command(
                id=message.command_id,
                heating_system_id=system_id,
                gateway_id=gateway_id,
                command_type=message.command_type,
                payload=message.parameters,
                issued_by=request.issued_by,
                created_at=message.issued_at,
            )
        )

        extra = {"command_id": str(message.command_id), "gateway_id": str(gateway_id)}
        started_at = utc_now()
        result = await self._publisher.publish(
            f"gateways/{gateway_id}/commands", message.model_dump_json().encode()
        )
        if result is PublishResult.REJECTED:
            logger.error("Command not sent", extra=extra)
            await self._repo.mark_unsent(message.command_id, "MQTT-Broker nicht erreichbar.")
            raise ServiceUnavailableError(
                f"Befehl {message.command_id} wurde nicht gesendet: MQTT-Broker nicht erreichbar."
            )
        if result is PublishResult.CONFIRMED:
            logger.info("Command sent", extra=extra)
            await self._repo.mark_sent(message.command_id, started_at)
        else:
            # Zustellung unklar: Der Befehl bleibt `pending`, eine spätere Antwort zählt trotzdem.
            logger.warning("Command delivery unconfirmed", extra=extra)
        return await self.get(message.command_id)

    async def _select_gateway(
        self, system_id: uuid.UUID, gateway_id: uuid.UUID | None
    ) -> uuid.UUID:
        if gateway_id is not None:
            gateway = await self._gateways.get(gateway_id)
            if gateway is None or gateway.heating_system_id != system_id:
                raise NotFoundError(f"Gateway {gateway_id} gehört nicht zur Anlage {system_id}.")
            if gateway.is_archived:
                raise ConflictError(f"Gateway {gateway_id} ist archiviert.")
            return gateway.id
        gateways, total = await self._gateways.list(
            limit=1, offset=0, heating_system_id=system_id, is_archived=False
        )
        if total == 0:
            raise ConflictError(f"Heizungsanlage {system_id} hat kein Gateway.")
        if total > 1:
            raise ConflictError(
                f"Heizungsanlage {system_id} hat mehrere Gateways, bitte gateway_id angeben."
            )
        return gateways[0].id

    async def get(self, command_id: uuid.UUID) -> Command:
        command = await self._repo.get(command_id)
        if command is None:
            raise NotFoundError(f"Befehl {command_id} nicht gefunden.")
        return command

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
        return await self._repo.list(
            limit=limit,
            offset=offset,
            heating_system_id=heating_system_id,
            gateway_id=gateway_id,
            status=status,
            command_type=command_type,
        )


class CommandAckService:
    def __init__(self, repo: CommandRepo) -> None:
        self._repo = repo

    async def handle_mqtt_message(self, topic: str, raw_payload: bytes) -> bool:
        gateway_id = parse_gateway_id(topic, "commands/ack")
        if gateway_id is None:
            logger.warning("Ignoring command ack on invalid topic", extra={"topic": topic})
            return False
        try:
            ack = CommandAck.model_validate(json.loads(raw_payload.decode("utf-8")))
        except (UnicodeDecodeError, json.JSONDecodeError, ValidationError) as exc:
            logger.warning(
                "Rejecting malformed command ack",
                extra={"gateway_id": str(gateway_id), "error": str(exc)},
            )
            return False

        recorded = await self._repo.record_ack(
            gateway_id=gateway_id,
            command_id=ack.command_id,
            status=ack.status,
            error=ack.error_message if ack.status == CommandStatus.FAILED else None,
            at=utc_now(),
        )
        extra = {
            "command_id": str(ack.command_id),
            "gateway_id": str(gateway_id),
            "status": ack.status.value,
        }
        if recorded:
            logger.info("Command ack recorded", extra=extra)
        else:
            logger.warning("Ignoring unknown or repeated command ack", extra=extra)
        return recorded
