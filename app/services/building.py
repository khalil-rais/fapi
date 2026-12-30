import uuid
from typing import Any, Protocol

from app.models.building import Building
from app.schemas.building import BuildingCreate, BuildingUpdate
from app.services.exceptions import NotFoundError


class BuildingRepo(Protocol):
    async def create(self, data: dict[str, Any]) -> Building: ...
    async def get(self, building_id: uuid.UUID) -> Building | None: ...
    async def list(
        self,
        *,
        limit: int,
        offset: int,
        city: str | None = None,
        is_archived: bool | None = None,
    ) -> tuple[list[Building], int]: ...
    async def update(self, building: Building, data: dict[str, Any]) -> Building: ...


class BuildingService:
    def __init__(self, repo: BuildingRepo) -> None:
        self._repo = repo

    async def create(self, payload: BuildingCreate) -> Building:
        return await self._repo.create(payload.model_dump())

    async def get(self, building_id: uuid.UUID) -> Building:
        building = await self._repo.get(building_id)
        if building is None:
            raise NotFoundError(f"Gebäude {building_id} nicht gefunden.")
        return building

    async def list(
        self,
        *,
        limit: int,
        offset: int,
        city: str | None = None,
        is_archived: bool | None = None,
    ) -> tuple[list[Building], int]:
        return await self._repo.list(limit=limit, offset=offset, city=city, is_archived=is_archived)

    async def update(self, building_id: uuid.UUID, payload: BuildingUpdate) -> Building:
        building = await self.get(building_id)
        data = payload.model_dump(exclude_unset=True)
        if not data:
            return building
        return await self._repo.update(building, data)

    async def archive(self, building_id: uuid.UUID) -> Building:
        building = await self.get(building_id)
        return await self._repo.update(building, {"is_archived": True})
