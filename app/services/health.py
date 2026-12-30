import asyncio
import logging
from dataclasses import dataclass
from typing import Protocol

logger = logging.getLogger(__name__)


class DatabasePing(Protocol):
    async def ping(self) -> None: ...


class MqttConnection(Protocol):
    def is_connected(self) -> bool: ...


@dataclass(frozen=True)
class Readiness:
    database: bool
    mqtt: bool

    @property
    def ready(self) -> bool:
        return self.database and self.mqtt


class HealthService:
    def __init__(self, database: DatabasePing, mqtt: MqttConnection, timeout: float) -> None:
        self._database = database
        self._mqtt = mqtt
        self._timeout = timeout

    async def check_readiness(self) -> Readiness:
        return Readiness(database=await self._database_ok(), mqtt=self._mqtt.is_connected())

    async def _database_ok(self) -> bool:
        try:
            async with asyncio.timeout(self._timeout):
                await self._database.ping()
        except Exception as exc:  # Jeder Fehler bedeutet hier: nicht bereit.
            logger.warning("Database check failed", extra={"error": repr(exc)})
            return False
        return True
