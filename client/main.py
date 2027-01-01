import asyncio
import logging
from collections.abc import AsyncIterator
from concurrent.futures import Future
from contextlib import asynccontextmanager

import httpx2
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError

from app.core.logging import configure_logging
from app.mqtt.client import MqttClient, PublishResult
from client.backend import BackendSync
from client.commands import execute_command
from client.config import ClientSettings
from client.router import router
from client.schemas import CommandMessage
from client.store import GATEWAYS, EntityStore
from client.ui_api import router as ui_router

logger = logging.getLogger(__name__)


async def handle_mqtt_command(
    store: EntityStore, mqtt_client: MqttClient, topic: str, payload: bytes
) -> None:
    """Leitet einen Befehl von `gateways/{backend_id}/commands` an das Gateway weiter."""
    gateway_id = topic.split("/")[1]
    gateway = store.find(GATEWAYS, gateway_id)
    if gateway is None:  # Gehört zu einem anderen Client am selben Broker.
        return
    try:
        message = CommandMessage.model_validate_json(payload)
    except ValidationError as exc:
        logger.warning(
            "Rejecting malformed command", extra={"gateway": gateway.name, "error": str(exc)}
        )
        return
    ack = execute_command(store, gateway, message)
    result = await mqtt_client.publish(
        f"gateways/{gateway_id}/commands/ack", ack.model_dump_json().encode()
    )
    logger.log(
        logging.INFO if result is PublishResult.CONFIRMED else logging.WARNING,
        "Command processed",
        extra={
            "gateway": gateway.name,
            "command_id": str(ack.command_id),
            "status": ack.status,
            "ack_delivery": result.name.lower(),
        },
    )


def create_app(settings: ClientSettings | None = None) -> FastAPI:
    settings = settings or ClientSettings()
    configure_logging(settings.log_level)
    store = EntityStore(settings.entities_dir)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        if store.seed():
            logger.info("Example entities created", extra={"path": str(settings.entities_dir)})
        loop = asyncio.get_running_loop()
        mqtt_client = MqttClient(settings.mqtt_host, settings.mqtt_port)

        def log_failure(future: Future[None]) -> None:
            if not future.cancelled() and (error := future.exception()) is not None:
                logger.error("Command handling failed", extra={"error": repr(error)})

        def on_command(topic: str, payload: bytes) -> None:
            asyncio.run_coroutine_threadsafe(
                handle_mqtt_command(store, mqtt_client, topic, payload), loop
            ).add_done_callback(log_failure)

        mqtt_client.subscribe("gateways/+/commands", on_command)
        async with httpx2.AsyncClient(base_url=settings.backend_url, timeout=10) as http:
            sync = BackendSync(store, http)
            sync_task = asyncio.create_task(sync.run_until_registered(settings.sync_retry_seconds))
            mqtt_client.start()
            try:
                yield
            finally:
                sync_task.cancel()
                await asyncio.gather(sync_task, return_exceptions=True)
                mqtt_client.stop()

    app = FastAPI(
        title="ThermoPilot Client",
        description="Gebäude, Heizungsanlagen und Gateways auf der Anlagenseite.",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.state.store = store
    app.state.settings = settings

    @app.get("/health", tags=["observability"], summary="Liveness: Der Prozess antwortet")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    app.include_router(router)
    app.include_router(ui_router)
    # Zuletzt, da der Pfad "/" alle übrigen Anfragen annimmt. Ohne Build gibt es nur die API.
    if settings.ui_dir.is_dir():
        app.mount("/", StaticFiles(directory=settings.ui_dir, html=True), name="ui")
    return app
