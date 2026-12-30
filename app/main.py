from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy.ext.asyncio import create_async_engine

from app.api import health
from app.core.config import Settings
from app.core.logging import configure_logging
from app.mqtt.client import MqttClient
from app.repositories.health import HealthRepository
from app.services.health import HealthService


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = create_async_engine(settings.database_url, pool_pre_ping=True)
        mqtt_client = MqttClient(settings.mqtt_host, settings.mqtt_port)
        app.state.health_service = HealthService(
            HealthRepository(engine), mqtt_client, settings.readiness_timeout_seconds
        )
        mqtt_client.start()
        try:
            yield
        finally:
            mqtt_client.stop()
            await engine.dispose()

    app = FastAPI(title="ThermoPilot", version="0.1.0", lifespan=lifespan)
    app.include_router(health.router)
    return app


app = create_app()
