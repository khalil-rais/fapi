import json
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from app.models.enums import GatewayStatus
from app.models.gateway import Gateway
from app.services.telemetry import TelemetryService, parse_gateway_id


class InMemoryTelemetryRepo:
    def __init__(self, gateway: Gateway | None) -> None:
        self.gateway = gateway
        self.records: dict[tuple[uuid.UUID, datetime], dict[str, Any]] = {}

    async def get_gateway(self, gateway_id: uuid.UUID) -> Gateway | None:
        if self.gateway is not None and self.gateway.id == gateway_id:
            return self.gateway
        return None

    async def insert_and_touch_gateway(
        self, gateway: Gateway, record: dict[str, Any], seen_at: datetime
    ) -> bool:
        key = (record["heating_system_id"], record["timestamp"])
        inserted = key not in self.records
        if inserted:
            self.records[key] = record
        gateway.status = GatewayStatus.ONLINE
        if gateway.last_seen_at is None or seen_at > gateway.last_seen_at:
            gateway.last_seen_at = seen_at
        return inserted


def _make_gateway() -> Gateway:
    return Gateway(
        id=uuid.uuid4(),
        heating_system_id=uuid.uuid4(),
        serial_number="GW-TEST-1",
        status=GatewayStatus.OFFLINE,
        firmware_version="1.0.0",
        last_seen_at=None,
    )


def _valid_payload(ts: datetime) -> bytes:
    return json.dumps(
        {
            "timestamp": ts.isoformat(),
            "flow_temp_c": 54.2,
            "return_temp_c": 41.8,
            "outdoor_temp_c": 3.5,
            "pressure_bar": 1.6,
            "energy_kwh": 2.4,
            "is_active": True,
        }
    ).encode("utf-8")


@pytest.mark.test_id("TC-016")
def test_parse_gateway_id() -> None:
    gw_id = uuid.uuid4()
    assert parse_gateway_id(f"gateways/{gw_id}/telemetry") == gw_id
    assert parse_gateway_id("gateways/not-a-uuid/telemetry") is None
    assert parse_gateway_id(f"gateways/{gw_id}/commands") is None


@pytest.mark.test_id("TC-017")
@pytest.mark.anyio
async def test_ingest_valid_duplicate_and_out_of_order() -> None:
    gateway = _make_gateway()
    repo = InMemoryTelemetryRepo(gateway)
    service = TelemetryService(repo)
    topic = f"gateways/{gateway.id}/telemetry"

    t2 = datetime(2026, 12, 30, 15, 0, 0, tzinfo=UTC)
    t1 = t2 - timedelta(minutes=5)

    assert await service.ingest_mqtt_message(topic, _valid_payload(t2)) is True
    assert gateway.status == GatewayStatus.ONLINE
    assert gateway.last_seen_at == t2

    # Duplikat mit gleichem Zeitstempel -> idempotent ignoriert
    assert await service.ingest_mqtt_message(topic, _valid_payload(t2)) is False
    assert len(repo.records) == 1

    # Älterer (unsortierter) Zeitstempel wird gespeichert, setzt last_seen_at aber nicht zurück
    assert await service.ingest_mqtt_message(topic, _valid_payload(t1)) is True
    assert len(repo.records) == 2
    assert gateway.last_seen_at == t2


@pytest.mark.test_id("TC-018")
@pytest.mark.anyio
async def test_ingest_rejects_malformed_and_unknown_without_crashing() -> None:
    gateway = _make_gateway()
    repo = InMemoryTelemetryRepo(gateway)
    service = TelemetryService(repo)
    topic = f"gateways/{gateway.id}/telemetry"

    assert await service.ingest_mqtt_message(topic, b"{kaputtes json") is False
    assert await service.ingest_mqtt_message(topic, b'{"flow_temp_c": 999}') is False
    infinite = _valid_payload(datetime.now(UTC)).replace(b"2.4", b"Infinity")
    assert await service.ingest_mqtt_message(topic, infinite) is False
    future = _valid_payload(datetime.now(UTC) + timedelta(hours=1))
    assert await service.ingest_mqtt_message(topic, future) is False
    assert (
        await service.ingest_mqtt_message(
            f"gateways/{uuid.uuid4()}/telemetry", _valid_payload(datetime.now(UTC))
        )
        is False
    )
    assert len(repo.records) == 0
    assert gateway.status == GatewayStatus.OFFLINE
