import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import SystemType
from app.models.heating_system import HeatingSystem


class HeatingSystemRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(self, data: dict[str, Any]) -> HeatingSystem:
        system = HeatingSystem(**data)
        self._session.add(system)
        await self._session.commit()
        await self._session.refresh(system)
        return system

    async def get(self, system_id: uuid.UUID) -> HeatingSystem | None:
        return await self._session.get(HeatingSystem, system_id)

    async def list(
        self,
        *,
        limit: int,
        offset: int,
        building_id: uuid.UUID | None = None,
        system_type: SystemType | None = None,
        is_archived: bool | None = None,
    ) -> tuple[list[HeatingSystem], int]:
        stmt = select(HeatingSystem)
        count_stmt = select(func.count()).select_from(HeatingSystem)

        if building_id is not None:
            stmt = stmt.where(HeatingSystem.building_id == building_id)
            count_stmt = count_stmt.where(HeatingSystem.building_id == building_id)
        if system_type is not None:
            stmt = stmt.where(HeatingSystem.system_type == system_type)
            count_stmt = count_stmt.where(HeatingSystem.system_type == system_type)
        if is_archived is not None:
            stmt = stmt.where(HeatingSystem.is_archived == is_archived)
            count_stmt = count_stmt.where(HeatingSystem.is_archived == is_archived)

        total = int((await self._session.scalar(count_stmt)) or 0)
        rows = list(
            (
                await self._session.scalars(
                    stmt.order_by(HeatingSystem.created_at.desc()).limit(limit).offset(offset)
                )
            ).all()
        )
        return rows, total

    async def update(self, system: HeatingSystem, data: dict[str, Any]) -> HeatingSystem:
        for key, value in data.items():
            setattr(system, key, value)
        await self._session.commit()
        await self._session.refresh(system)
        return system
