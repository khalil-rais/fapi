import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db_session
from app.models.enums import GatewayStatus
from app.repositories.gateway import GatewayRepository
from app.repositories.heating_system import HeatingSystemRepository
from app.schemas.common import PaginatedResponse
from app.schemas.gateway import GatewayCreate, GatewayRead, GatewayUpdate
from app.services.gateway import GatewayService

router = APIRouter(prefix="/gateways", tags=["gateways"])


def get_gateway_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> GatewayService:
    return GatewayService(GatewayRepository(session), HeatingSystemRepository(session))


@router.post(
    "",
    response_model=GatewayRead,
    status_code=status.HTTP_201_CREATED,
    summary="IoT-Gateway provisionieren",
)
async def create_gateway(
    payload: GatewayCreate,
    service: Annotated[GatewayService, Depends(get_gateway_service)],
) -> GatewayRead:
    return GatewayRead.model_validate(await service.create(payload))


@router.get(
    "",
    response_model=PaginatedResponse[GatewayRead],
    summary="IoT-Gateways auflisten (mit Filter und Paginierung)",
)
async def list_gateways(
    service: Annotated[GatewayService, Depends(get_gateway_service)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    heating_system_id: Annotated[uuid.UUID | None, Query()] = None,
    gateway_status: Annotated[GatewayStatus | None, Query(alias="status")] = None,
    is_archived: Annotated[bool | None, Query()] = None,
) -> PaginatedResponse[GatewayRead]:
    items, total = await service.list(
        limit=limit,
        offset=offset,
        heating_system_id=heating_system_id,
        status=gateway_status,
        is_archived=is_archived,
    )
    return PaginatedResponse(
        items=[GatewayRead.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{gateway_id}", response_model=GatewayRead, summary="IoT-Gateway abrufen")
async def get_gateway(
    gateway_id: uuid.UUID,
    service: Annotated[GatewayService, Depends(get_gateway_service)],
) -> GatewayRead:
    return GatewayRead.model_validate(await service.get(gateway_id))


@router.patch(
    "/{gateway_id}",
    response_model=GatewayRead,
    summary="IoT-Gateway aktualisieren",
)
async def update_gateway(
    gateway_id: uuid.UUID,
    payload: GatewayUpdate,
    service: Annotated[GatewayService, Depends(get_gateway_service)],
) -> GatewayRead:
    return GatewayRead.model_validate(await service.update(gateway_id, payload))


@router.post(
    "/{gateway_id}/archive",
    response_model=GatewayRead,
    summary="IoT-Gateway archivieren",
)
async def archive_gateway(
    gateway_id: uuid.UUID,
    service: Annotated[GatewayService, Depends(get_gateway_service)],
) -> GatewayRead:
    return GatewayRead.model_validate(await service.archive(gateway_id))
