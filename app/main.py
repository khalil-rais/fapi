import asyncio
import logging
from collections.abc import AsyncIterator, Callable, Coroutine
from concurrent.futures import Future
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.ext.asyncio import create_async_engine

from app.api import health
from app.api.v1 import router as v1_router
from app.core.config import Settings
from app.core.logging import configure_logging
from app.db.session import create_session_factory
from app.mqtt.client import MessageCallback, MqttClient
from app.repositories.alert import AlertRepository
from app.repositories.command import CommandRepository
from app.repositories.health import HealthRepository
from app.repositories.telemetry import TelemetryRepository
from app.services.alert import AlertService
from app.services.command import CommandAckService
from app.services.exceptions import ConflictError, NotFoundError, ServiceUnavailableError
from app.services.gateway_monitor import GatewayMonitor
from app.services.health import HealthService
from app.services.telemetry import TelemetryService

logger = logging.getLogger(__name__)

MessageHandler = Callable[[str, bytes], Coroutine[Any, Any, None]]

OPENAPI_TAGS = [
    {"name": "observability", "description": "Liveness- und Readiness-Prüfungen"},
    {"name": "meta", "description": "Versionierte API-Basisinformationen"},
    {"name": "buildings", "description": "Verwaltung von Gebäuden"},
    {"name": "heating-systems", "description": "Verwaltung von Heizungsanlagen"},
    {"name": "gateways", "description": "Provisionierung und Status von IoT-Gateways"},
    {"name": "analytics", "description": "Zeitreihen-Abfragen, Effizienz- und CO₂-Berichte"},
    {"name": "alerts", "description": "Störungsmeldungen und deren Bestätigung"},
    {"name": "commands", "description": "Fernoptimierung und Audit-Log der Befehle"},
]


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        loop = asyncio.get_running_loop()
        engine = create_async_engine(settings.database_url, pool_pre_ping=True)
        session_factory = create_session_factory(engine)
        mqtt_client = MqttClient(settings.mqtt_host, settings.mqtt_port)

        async def _handle_telemetry(topic: str, payload: bytes) -> None:
            async with session_factory() as session:
                service = TelemetryService(
                    TelemetryRepository(session), AlertService(AlertRepository(session))
                )
                await service.ingest_mqtt_message(topic, payload)

        async def _handle_command_ack(topic: str, payload: bytes) -> None:
            async with session_factory() as session:
                await CommandAckService(CommandRepository(session)).handle_mqtt_message(
                    topic, payload
                )

        def _on_event_loop(handler: MessageHandler) -> MessageCallback:
            """Führt den Handler aus dem paho-Thread heraus in der Event-Loop aus."""

            def callback(topic: str, payload: bytes) -> None:
                def log_failure(future: Future[None]) -> None:
                    if not future.cancelled() and (error := future.exception()) is not None:
                        logger.error(
                            "MQTT message handling failed",
                            extra={"topic": topic, "error": repr(error)},
                        )

                asyncio.run_coroutine_threadsafe(handler(topic, payload), loop).add_done_callback(
                    log_failure
                )

            return callback

        mqtt_client.subscribe("gateways/+/telemetry", _on_event_loop(_handle_telemetry))
        mqtt_client.subscribe("gateways/+/commands/ack", _on_event_loop(_handle_command_ack))

        gateway_timeout = timedelta(minutes=settings.gateway_timeout_minutes)

        async def _check_gateways(now: datetime) -> None:
            async with session_factory() as session:
                await AlertService(AlertRepository(session)).check_gateways(now, gateway_timeout)

        monitor = GatewayMonitor(_check_gateways, mqtt_client.is_connected, gateway_timeout)

        app.state.engine = engine
        app.state.session_factory = session_factory
        app.state.mqtt_client = mqtt_client
        app.state.health_service = HealthService(
            HealthRepository(engine), mqtt_client, settings.readiness_timeout_seconds
        )
        mqtt_client.start()
        monitor_task = asyncio.create_task(monitor.run(settings.gateway_check_interval_seconds))
        try:
            yield
        finally:
            monitor_task.cancel()
            await asyncio.gather(monitor_task, return_exceptions=True)
            mqtt_client.stop()
            await engine.dispose()

    app = FastAPI(
        title="ThermoPilot API",
        description="Backend für IoT-Heizungstelemetrie, Fehlererkennung und Fernoptimierung.",
        version="0.1.0",
        openapi_tags=OPENAPI_TAGS,
        lifespan=lifespan,
    )
    app.state.settings = settings

    @app.exception_handler(NotFoundError)
    async def not_found_handler(_request: Request, exc: NotFoundError) -> JSONResponse:
        return JSONResponse(status_code=status.HTTP_404_NOT_FOUND, content={"detail": str(exc)})

    @app.exception_handler(ConflictError)
    async def conflict_handler(_request: Request, exc: ConflictError) -> JSONResponse:
        return JSONResponse(status_code=status.HTTP_409_CONFLICT, content={"detail": str(exc)})

    @app.exception_handler(ServiceUnavailableError)
    async def unavailable_handler(_request: Request, exc: ServiceUnavailableError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, content={"detail": str(exc)}
        )

    app.include_router(health.router)
    app.include_router(v1_router.router)
    # Ohne Build gibt es nur die API. Eigener Pfad, damit die Oberfläche keine API-Routen verdeckt.
    if settings.ui_dir.is_dir():

        @app.get("/", include_in_schema=False)
        async def open_ui() -> RedirectResponse:
            return RedirectResponse("/ui/")

        app.mount("/ui", StaticFiles(directory=settings.ui_dir, html=True), name="ui")
    return app


app = create_app()
