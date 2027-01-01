import asyncio
import logging
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta

from app.db.base import utc_now

logger = logging.getLogger(__name__)


class GatewayMonitor:
    """Prüft periodisch auf Gateways ohne Telemetrie.

    Geprüft wird erst, wenn das Backend selbst mindestens einen Timeout lang empfangsbereit war.
    Sonst gälten nach einem Neustart oder Broker-Ausfall alle Gateways als ausgefallen.
    """

    def __init__(
        self,
        check: Callable[[datetime], Awaitable[None]],
        is_listening: Callable[[], bool],
        timeout: timedelta,
    ) -> None:
        self._check = check
        self._is_listening = is_listening
        self._timeout = timeout
        self._listening_since: datetime | None = None

    async def tick(self, now: datetime) -> None:
        if not self._is_listening():
            self._listening_since = None
            return
        if self._listening_since is None:
            self._listening_since = now
        if now - self._listening_since >= self._timeout:
            await self._check(now)

    async def run(self, interval_seconds: float) -> None:
        while True:
            try:
                await self.tick(utc_now())
            except Exception:  # Ein Datenbankausfall darf die Überwachung nicht beenden.
                logger.exception("Gateway check failed")
            await asyncio.sleep(interval_seconds)
