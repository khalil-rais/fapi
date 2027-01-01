import uuid
from typing import Any, Protocol

from app.models.enums import GatewayStatus
from app.models.gateway import Gateway
from app.models.heating_system import HeatingSystem
from app.schemas.gateway import GatewayCreate, GatewayUpdate
from app.services.exceptions import ConflictError, NotFoundError


class HeatingSystemLookup(Protocol):
    async def get(self, system_id: uuid.UUID) -> HeatingSystem | None: ...


class GatewayRepo(Protocol):
    async def create(self, data: dict[str, Any]) -> Gateway: ...
    async def get(self, gateway_id: uuid.UUID) -> Gateway | None: ...
    async def get_by_serial(self, serial_number: str) -> Gateway | None: ...
    async def list(
        self,
        *,
        limit: int,
        offset: int,
        heating_system_id: uuid.UUID | None = None,
        status: GatewayStatus | None = None,
        is_archived: bool | None = None,
    ) -> tuple[list[Gateway], int]: ...
    async def update(self, gateway: Gateway, data: dict[str, Any]) -> Gateway: ...


class GatewayService:
    def __init__(self, repo: GatewayRepo, heating_systems: HeatingSystemLookup) -> None:
        self._repo = repo
        self._heating_systems = heating_systems

    async def create(self, payload: GatewayCreate) -> Gateway:
        if await self._heating_systems.get(payload.heating_system_id) is None:
            raise NotFoundError(f"Heizungsanlage {payload.heating_system_id} nicht gefunden.")
        if await self._repo.get_by_serial(payload.serial_number) is not None:
            raise ConflictError(
                f"Gateway mit Seriennummer '{payload.serial_number}' existiert bereits."
            )
        return await self._repo.create(payload.model_dump())

    async def get(self, gateway_id: uuid.UUID) -> Gateway:
        gateway = await self._repo.get(gateway_id)
        if gateway is None:
            raise NotFoundError(f"Gateway {gateway_id} nicht gefunden.")
        return gateway

    async def list(
        self,
        *,
        limit: int,
        offset: int,
        heating_system_id: uuid.UUID | None = None,
        status: GatewayStatus | None = None,
        is_archived: bool | None = None,
    ) -> tuple[list[Gateway], int]:
        return await self._repo.list(
            limit=limit,
            offset=offset,
            heating_system_id=heating_system_id,
            status=status,
            is_archived=is_archived,
        )

    async def update(self, gateway_id: uuid.UUID, payload: GatewayUpdate) -> Gateway:
        gateway = await self.get(gateway_id)
        data = payload.model_dump(exclude_unset=True)
        if "heating_system_id" in data and data["heating_system_id"] is not None:
            if await self._heating_systems.get(data["heating_system_id"]) is None:
                raise NotFoundError(f"Heizungsanlage {data['heating_system_id']} nicht gefunden.")
        if not data:
            return gateway
        return await self._repo.update(gateway, data)

    async def archive(self, gateway_id: uuid.UUID) -> Gateway:
        """Behält Befehle und Messwerte, gibt aber die Seriennummer wieder frei."""
        gateway = await self.get(gateway_id)
        return await self._repo.update(
            gateway, {"is_archived": True, "status": GatewayStatus.OFFLINE}
        )
