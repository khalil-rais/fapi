import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db_session
from app.repositories.building import BuildingRepository
from app.schemas.building import BuildingCreate, BuildingRead, BuildingUpdate
from app.schemas.common import PaginatedResponse
from app.services.building import BuildingService

router = APIRouter(prefix="/buildings", tags=["buildings"])


def get_building_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> BuildingService:
    return BuildingService(BuildingRepository(session))


@router.post(
    "",
    response_model=BuildingRead,
    status_code=status.HTTP_201_CREATED,
    summary="Gebäude anlegen",
)
async def create_building(
    payload: BuildingCreate,
    service: Annotated[BuildingService, Depends(get_building_service)],
) -> BuildingRead:
    building = await service.create(payload)
    return BuildingRead.model_validate(building)


@router.get(
    "",
    response_model=PaginatedResponse[BuildingRead],
    summary="Gebäude auflisten (mit Filter und Paginierung)",
)
async def list_buildings(
    service: Annotated[BuildingService, Depends(get_building_service)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    city: Annotated[str | None, Query()] = None,
    is_archived: Annotated[bool | None, Query()] = None,
) -> PaginatedResponse[BuildingRead]:
    items, total = await service.list(
        limit=limit, offset=offset, city=city, is_archived=is_archived
    )
    return PaginatedResponse(
        items=[BuildingRead.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{building_id}", response_model=BuildingRead, summary="Gebäude abrufen")
async def get_building(
    building_id: uuid.UUID,
    service: Annotated[BuildingService, Depends(get_building_service)],
) -> BuildingRead:
    return BuildingRead.model_validate(await service.get(building_id))


@router.patch("/{building_id}", response_model=BuildingRead, summary="Gebäude aktualisieren")
async def update_building(
    building_id: uuid.UUID,
    payload: BuildingUpdate,
    service: Annotated[BuildingService, Depends(get_building_service)],
) -> BuildingRead:
    return BuildingRead.model_validate(await service.update(building_id, payload))


@router.post(
    "/{building_id}/archive",
    response_model=BuildingRead,
    summary="Gebäude archivieren",
)
async def archive_building(
    building_id: uuid.UUID,
    service: Annotated[BuildingService, Depends(get_building_service)],
) -> BuildingRead:
    return BuildingRead.model_validate(await service.archive(building_id))
