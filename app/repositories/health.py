from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine


class HealthRepository:
    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine

    async def ping(self) -> None:
        """Löst eine Exception aus, wenn die Datenbank nicht erreichbar ist."""
        async with self._engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
