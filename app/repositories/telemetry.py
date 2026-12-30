import uuid
from datetime import datetime
from typing import Any

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import GatewayStatus
from app.models.gateway import Gateway
from app.models.telemetry import Telemetry


class TelemetryRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_gateway(self, gateway_id: uuid.UUID) -> Gateway | None:
        return await self._session.get(Gateway, gateway_id)

    async def insert_and_touch_gateway(
        self, gateway: Gateway, record: dict[str, Any], seen_at: datetime
    ) -> bool:
        """Speichert Telemetrie idempotent und aktualisiert den Gateway-Status."""
        stmt = (
            insert(Telemetry)
            .values(**record)
            .on_conflict_do_nothing(index_elements=["heating_system_id", "timestamp"])
            .returning(Telemetry.timestamp)
        )
        inserted = (await self._session.execute(stmt)).first() is not None

        gateway.status = GatewayStatus.ONLINE
        if gateway.last_seen_at is None or seen_at > gateway.last_seen_at:
            gateway.last_seen_at = seen_at

        await self._session.commit()
        return inserted
