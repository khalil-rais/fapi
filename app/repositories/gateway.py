import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import GatewayStatus
from app.models.gateway import Gateway


class GatewayRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(self, data: dict[str, Any]) -> Gateway:
        gateway = Gateway(**data)
        self._session.add(gateway)
        await self._session.commit()
        await self._session.refresh(gateway)
        return gateway

    async def get(self, gateway_id: uuid.UUID) -> Gateway | None:
        return await self._session.get(Gateway, gateway_id)

    async def get_by_serial(self, serial_number: str) -> Gateway | None:
        """Sucht unter aktiven Gateways; nur dort ist die Seriennummer eindeutig."""
        stmt = select(Gateway).where(
            Gateway.serial_number == serial_number, Gateway.is_archived.is_(False)
        )
        return await self._session.scalar(stmt)

    async def list(
        self,
        *,
        limit: int,
        offset: int,
        heating_system_id: uuid.UUID | None = None,
        status: GatewayStatus | None = None,
        is_archived: bool | None = None,
    ) -> tuple[list[Gateway], int]:
        stmt = select(Gateway)
        count_stmt = select(func.count()).select_from(Gateway)

        if heating_system_id is not None:
            stmt = stmt.where(Gateway.heating_system_id == heating_system_id)
            count_stmt = count_stmt.where(Gateway.heating_system_id == heating_system_id)
        if is_archived is not None:
            stmt = stmt.where(Gateway.is_archived.is_(is_archived))
            count_stmt = count_stmt.where(Gateway.is_archived.is_(is_archived))
        if status is not None:
            stmt = stmt.where(Gateway.status == status)
            count_stmt = count_stmt.where(Gateway.status == status)

        total = int((await self._session.scalar(count_stmt)) or 0)
        rows = list(
            (
                await self._session.scalars(
                    stmt.order_by(Gateway.created_at.desc()).limit(limit).offset(offset)
                )
            ).all()
        )
        return rows, total

    async def update(self, gateway: Gateway, data: dict[str, Any]) -> Gateway:
        for key, value in data.items():
            setattr(gateway, key, value)
        await self._session.commit()
        await self._session.refresh(gateway)
        return gateway
