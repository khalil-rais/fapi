import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db_session
from app.models.enums import CommandStatus, CommandType
from app.mqtt.client import MqttClient
from app.repositories.command import CommandRepository
from app.repositories.gateway import GatewayRepository
from app.repositories.heating_system import HeatingSystemRepository
from app.schemas.command import CommandCreate, CommandRead
from app.schemas.common import PaginatedResponse
from app.services.command import CommandService

router = APIRouter(tags=["commands"])


def get_command_service(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> CommandService:
    mqtt_client: MqttClient = request.app.state.mqtt_client
    return CommandService(
        CommandRepository(session),
        HeatingSystemRepository(session),
        GatewayRepository(session),
        mqtt_client,
    )


@router.post(
    "/heating-systems/{system_id}/commands",
    status_code=status.HTTP_201_CREATED,
    summary="Befehl an eine Heizungsanlage senden",
    responses={503: {"description": "MQTT-Broker nicht erreichbar, Befehl nicht gesendet"}},
)
async def send_command(
    system_id: uuid.UUID,
    payload: CommandCreate,
    service: Annotated[CommandService, Depends(get_command_service)],
) -> CommandRead:
    return CommandRead.model_validate(await service.send(system_id, payload))


@router.get("/commands", summary="Audit-Log der Befehle (mit Filter und Paginierung)")
async def list_commands(
    service: Annotated[CommandService, Depends(get_command_service)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    heating_system_id: Annotated[uuid.UUID | None, Query()] = None,
    gateway_id: Annotated[uuid.UUID | None, Query()] = None,
    command_status: Annotated[CommandStatus | None, Query(alias="status")] = None,
    command_type: Annotated[CommandType | None, Query()] = None,
) -> PaginatedResponse[CommandRead]:
    items, total = await service.list(
        limit=limit,
        offset=offset,
        heating_system_id=heating_system_id,
        gateway_id=gateway_id,
        status=command_status,
        command_type=command_type,
    )
    return PaginatedResponse(
        items=[CommandRead.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/commands/{command_id}", summary="Befehl und Status abrufen")
async def get_command(
    command_id: uuid.UUID,
    service: Annotated[CommandService, Depends(get_command_service)],
) -> CommandRead:
    return CommandRead.model_validate(await service.get(command_id))
