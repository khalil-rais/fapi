import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.building import Building


class BuildingRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(self, data: dict[str, Any]) -> Building:
        building = Building(**data)
        self._session.add(building)
        await self._session.commit()
        await self._session.refresh(building)
        return building

    async def get(self, building_id: uuid.UUID) -> Building | None:
        return await self._session.get(Building, building_id)

    async def list(
        self,
        *,
        limit: int,
        offset: int,
        city: str | None = None,
        is_archived: bool | None = None,
    ) -> tuple[list[Building], int]:
        stmt = select(Building)
        count_stmt = select(func.count()).select_from(Building)

        if city is not None:
            stmt = stmt.where(Building.city.ilike(city))
            count_stmt = count_stmt.where(Building.city.ilike(city))
        if is_archived is not None:
            stmt = stmt.where(Building.is_archived == is_archived)
            count_stmt = count_stmt.where(Building.is_archived == is_archived)

        total = int((await self._session.scalar(count_stmt)) or 0)
        rows = list(
            (
                await self._session.scalars(
                    stmt.order_by(Building.created_at.desc()).limit(limit).offset(offset)
                )
            ).all()
        )
        return rows, total

    async def update(self, building: Building, data: dict[str, Any]) -> Building:
        for key, value in data.items():
            setattr(building, key, value)
        await self._session.commit()
        await self._session.refresh(building)
        return building
