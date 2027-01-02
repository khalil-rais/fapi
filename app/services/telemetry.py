import json
import logging
import uuid
from datetime import datetime
from typing import Any, Protocol

from pydantic import ValidationError

from app.models.gateway import Gateway
from app.schemas.telemetry import TelemetryPayload

logger = logging.getLogger(__name__)


class TelemetryRepo(Protocol):
    async def get_gateway(self, gateway_id: uuid.UUID) -> Gateway | None: ...
    async def insert_and_touch_gateway(
        self, gateway: Gateway, record: dict[str, Any], seen_at: datetime
    ) -> bool: ...


class TelemetryEvaluator(Protocol):
    async def evaluate_telemetry(self, system_id: uuid.UUID, sample: TelemetryPayload) -> None: ...


def parse_gateway_id(topic: str, suffix: str = "telemetry") -> uuid.UUID | None:
    """Extrahiert gateway_id aus `gateways/{gateway_id}/{suffix}`."""
    parts = topic.split("/", 2)
    if len(parts) != 3 or parts[0] != "gateways" or parts[2] != suffix:
        return None
    try:
        return uuid.UUID(parts[1])
    except ValueError:
        return None


class TelemetryService:
    def __init__(self, repo: TelemetryRepo, evaluator: TelemetryEvaluator | None = None) -> None:
        self._repo = repo
        self._evaluator = evaluator

    async def ingest_mqtt_message(self, topic: str, raw_payload: bytes) -> bool:
        gateway_id = parse_gateway_id(topic)
        if gateway_id is None:
            logger.warning("Ignoring telemetry on invalid topic", extra={"topic": topic})
            return False

        try:
            decoded = json.loads(raw_payload.decode("utf-8"))
            payload = TelemetryPayload.model_validate(decoded)
        except (UnicodeDecodeError, json.JSONDecodeError, ValidationError) as exc:
            logger.warning(
                "Rejecting malformed telemetry payload",
                extra={"topic": topic, "gateway_id": str(gateway_id), "error": str(exc)},
            )
            return False

        gateway = await self._repo.get_gateway(gateway_id)
        if gateway is None or gateway.is_archived:
            logger.warning(
                "Ignoring telemetry for unknown or archived gateway",
                extra={"gateway_id": str(gateway_id)},
            )
            return False

        record = {
            "heating_system_id": gateway.heating_system_id,
            "gateway_id": gateway.id,
            **payload.model_dump(),
        }
        inserted = await self._repo.insert_and_touch_gateway(
            gateway, record, seen_at=payload.timestamp
        )
        if not inserted:
            logger.info(
                "Duplicate telemetry ignored",
                extra={
                    "gateway_id": str(gateway.id),
                    "measured_at": payload.timestamp.isoformat(),
                },
            )
        elif self._evaluator is not None:
            await self._evaluator.evaluate_telemetry(gateway.heating_system_id, payload)
        return inserted
