import uuid
from typing import Any, Protocol

from app.models.building import Building
from app.models.enums import SystemType
from app.models.heating_system import HeatingSystem
from app.schemas.heating_system import HeatingSystemCreate, HeatingSystemUpdate
from app.services.exceptions import NotFoundError


class BuildingLookup(Protocol):
    async def get(self, building_id: uuid.UUID) -> Building | None: ...


class HeatingSystemRepo(Protocol):
    async def create(self, data: dict[str, Any]) -> HeatingSystem: ...
    async def get(self, system_id: uuid.UUID) -> HeatingSystem | None: ...
    async def list(
        self,
        *,
        limit: int,
        offset: int,
        building_id: uuid.UUID | None = None,
        system_type: SystemType | None = None,
        is_archived: bool | None = None,
    ) -> tuple[list[HeatingSystem], int]: ...
    async def update(self, system: HeatingSystem, data: dict[str, Any]) -> HeatingSystem: ...


class HeatingSystemService:
    def __init__(self, repo: HeatingSystemRepo, buildings: BuildingLookup) -> None:
        self._repo = repo
        self._buildings = buildings

    async def create(self, payload: HeatingSystemCreate) -> HeatingSystem:
        if await self._buildings.get(payload.building_id) is None:
            raise NotFoundError(f"Gebäude {payload.building_id} nicht gefunden.")
        return await self._repo.create(payload.model_dump())

    async def get(self, system_id: uuid.UUID) -> HeatingSystem:
        system = await self._repo.get(system_id)
        if system is None:
            raise NotFoundError(f"Heizungsanlage {system_id} nicht gefunden.")
        return system

    async def list(
        self,
        *,
        limit: int,
        offset: int,
        building_id: uuid.UUID | None = None,
        system_type: SystemType | None = None,
        is_archived: bool | None = None,
    ) -> tuple[list[HeatingSystem], int]:
        return await self._repo.list(
            limit=limit,
            offset=offset,
            building_id=building_id,
            system_type=system_type,
            is_archived=is_archived,
        )

    async def update(self, system_id: uuid.UUID, payload: HeatingSystemUpdate) -> HeatingSystem:
        system = await self.get(system_id)
        data = payload.model_dump(exclude_unset=True)
        if not data:
            return system
        return await self._repo.update(system, data)

    async def archive(self, system_id: uuid.UUID) -> HeatingSystem:
        system = await self.get(system_id)
        return await self._repo.update(system, {"is_archived": True})
