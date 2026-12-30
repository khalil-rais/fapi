import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db_session
from app.models.enums import SystemType
from app.repositories.building import BuildingRepository
from app.repositories.heating_system import HeatingSystemRepository
from app.schemas.common import PaginatedResponse
from app.schemas.heating_system import (
    HeatingSystemCreate,
    HeatingSystemRead,
    HeatingSystemUpdate,
)
from app.services.heating_system import HeatingSystemService

router = APIRouter(prefix="/heating-systems", tags=["heating-systems"])


def get_heating_system_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> HeatingSystemService:
    return HeatingSystemService(HeatingSystemRepository(session), BuildingRepository(session))


@router.post(
    "",
    response_model=HeatingSystemRead,
    status_code=status.HTTP_201_CREATED,
    summary="Heizungsanlage anlegen",
)
async def create_heating_system(
    payload: HeatingSystemCreate,
    service: Annotated[HeatingSystemService, Depends(get_heating_system_service)],
) -> HeatingSystemRead:
    return HeatingSystemRead.model_validate(await service.create(payload))


@router.get(
    "",
    response_model=PaginatedResponse[HeatingSystemRead],
    summary="Heizungsanlagen auflisten (mit Filter und Paginierung)",
)
async def list_heating_systems(
    service: Annotated[HeatingSystemService, Depends(get_heating_system_service)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    building_id: Annotated[uuid.UUID | None, Query()] = None,
    system_type: Annotated[SystemType | None, Query()] = None,
    is_archived: Annotated[bool | None, Query()] = None,
) -> PaginatedResponse[HeatingSystemRead]:
    items, total = await service.list(
        limit=limit,
        offset=offset,
        building_id=building_id,
        system_type=system_type,
        is_archived=is_archived,
    )
    return PaginatedResponse(
        items=[HeatingSystemRead.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{system_id}",
    response_model=HeatingSystemRead,
    summary="Heizungsanlage abrufen",
)
async def get_heating_system(
    system_id: uuid.UUID,
    service: Annotated[HeatingSystemService, Depends(get_heating_system_service)],
) -> HeatingSystemRead:
    return HeatingSystemRead.model_validate(await service.get(system_id))


@router.patch(
    "/{system_id}",
    response_model=HeatingSystemRead,
    summary="Heizungsanlage aktualisieren",
)
async def update_heating_system(
    system_id: uuid.UUID,
    payload: HeatingSystemUpdate,
    service: Annotated[HeatingSystemService, Depends(get_heating_system_service)],
) -> HeatingSystemRead:
    return HeatingSystemRead.model_validate(await service.update(system_id, payload))


@router.post(
    "/{system_id}/archive",
    response_model=HeatingSystemRead,
    summary="Heizungsanlage archivieren",
)
async def archive_heating_system(
    system_id: uuid.UUID,
    service: Annotated[HeatingSystemService, Depends(get_heating_system_service)],
) -> HeatingSystemRead:
    return HeatingSystemRead.model_validate(await service.archive(system_id))
