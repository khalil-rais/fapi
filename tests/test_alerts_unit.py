import uuid
from datetime import UTC, datetime, timedelta

import pytest

from app.services.alert_rules import FLOW_TEMP_GRACE, Verdict, check_flow_temp, check_pressure
from app.services.gateway_monitor import GatewayMonitor
from app.services.telemetry import TelemetryService
from tests.test_telemetry_unit import InMemoryTelemetryRepo, _make_gateway, _valid_payload

NOW = datetime(2026, 12, 30, 12, 0, tzinfo=UTC)


@pytest.mark.test_id("TC-024")
@pytest.mark.parametrize(
    ("pressure", "expected"),
    [
        (0.99, Verdict.FAULT),
        (1.0, Verdict.UNDECIDED),
        (1.09, Verdict.UNDECIDED),
        (1.1, Verdict.NORMAL),
    ],
)
def test_pressure_rule(pressure: float, expected: Verdict) -> None:
    assert check_pressure(pressure) is expected


@pytest.mark.test_id("TC-025")
@pytest.mark.parametrize(
    ("flow", "target", "active", "low_for", "expected"),
    [
        (40.0, 55.0, True, FLOW_TEMP_GRACE, Verdict.FAULT),
        (40.0, 55.0, True, FLOW_TEMP_GRACE - timedelta(seconds=1), Verdict.UNDECIDED),
        (50.0, 55.0, True, FLOW_TEMP_GRACE, Verdict.NORMAL),
        (40.0, 55.0, False, timedelta(0), Verdict.UNDECIDED),
        (40.0, None, True, timedelta(0), Verdict.NORMAL),
    ],
    ids=["too-cold", "warming-up", "within-tolerance", "inactive", "no-target"],
)
def test_flow_temp_rule(
    flow: float, target: float | None, active: bool, low_for: timedelta, expected: Verdict
) -> None:
    verdict = check_flow_temp(flow_temp_c=flow, target_c=target, is_active=active, low_for=low_for)
    assert verdict is expected


@pytest.mark.test_id("TC-026")
@pytest.mark.anyio
async def test_gateway_monitor_waits_until_backend_was_listening() -> None:
    checks: list[datetime] = []
    connected = True

    async def check(now: datetime) -> None:
        checks.append(now)

    monitor = GatewayMonitor(check, lambda: connected, timedelta(minutes=5))
    await monitor.tick(NOW)
    await monitor.tick(NOW + timedelta(minutes=4))
    assert checks == []
    await monitor.tick(NOW + timedelta(minutes=5))
    assert len(checks) == 1

    # Nach einem Broker-Ausfall beginnt die Wartezeit von vorn.
    connected = False
    await monitor.tick(NOW + timedelta(minutes=6))
    connected = True
    await monitor.tick(NOW + timedelta(minutes=7))
    await monitor.tick(NOW + timedelta(minutes=11))
    assert len(checks) == 1
    await monitor.tick(NOW + timedelta(minutes=12))
    assert len(checks) == 2


@pytest.mark.test_id("TC-027")
@pytest.mark.anyio
async def test_only_new_telemetry_is_evaluated() -> None:
    evaluated: list[uuid.UUID] = []

    class Evaluator:
        async def evaluate_telemetry(self, system_id: uuid.UUID, sample: object) -> None:
            evaluated.append(system_id)

    gateway = _make_gateway()
    service = TelemetryService(InMemoryTelemetryRepo(gateway), Evaluator())
    topic = f"gateways/{gateway.id}/telemetry"
    await service.ingest_mqtt_message(topic, _valid_payload(NOW))
    await service.ingest_mqtt_message(topic, _valid_payload(NOW))
    await service.ingest_mqtt_message(topic, b"{kaputt")
    assert evaluated == [gateway.heating_system_id]
