import json
import random
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from app.mqtt.client import PublishResult
from app.schemas.telemetry import TelemetryPayload
from app.services.alert_rules import (
    FLOW_TEMP_GRACE,
    MIN_PRESSURE_BAR,
    PRESSURE_RECOVERY_BAR,
    is_flow_temp_low,
)
from client.schemas import HeatingSystemSettings, NightSetback
from client.simulation import HeatingSimulation, setback_reduction
from client.simulator import Simulator
from client.store import GATEWAYS, EntityStore

START = datetime(2026, 12, 30, 12, 0, tzinfo=UTC)
STEP = timedelta(seconds=5)
SETBACK = NightSetback(enabled=True, start_time="22:00", end_time="05:30", reduction_k=8)


def _settings(**changes: Any) -> HeatingSystemSettings:
    values: dict[str, Any] = {
        "building": "rathaus",
        "name": "Kessel",
        "system_type": "gas",
        "nominal_power_kw": 100.0,
        "target_flow_temp_c": 60.0,
    }
    return HeatingSystemSettings.model_validate(values | changes)


def _run(
    simulation: HeatingSimulation, settings: HeatingSystemSettings, start: datetime, hours: float
) -> list[TelemetryPayload]:
    samples = []
    for index in range(int(timedelta(hours=hours) / STEP)):
        now = start + index * STEP
        simulation.step(settings, STEP.total_seconds(), now)
        values = simulation.measurement(settings, now)
        samples.append(TelemetryPayload.model_validate({"timestamp": now, **values}))
        simulation.mark_sent()
    return samples


def _longest_low_phase(samples: list[TelemetryPayload], target: float) -> timedelta:
    longest, since = timedelta(0), None
    for sample in samples:
        if sample.is_active and is_flow_temp_low(sample.flow_temp_c, target):
            since = since or sample.timestamp
            longest = max(longest, sample.timestamp - since)
        else:
            since = None
    return longest


@pytest.mark.test_id("TC-048")
@pytest.mark.parametrize("setback", [None, SETBACK], ids=["constant", "night-setback"])
def test_normal_operation_is_valid_and_raises_no_alarm(setback: NightSetback | None) -> None:
    settings = _settings(night_setback=setback)
    samples = _run(HeatingSimulation(random.Random(1), 0), settings, START, hours=24)

    assert {sample.is_active for sample in samples} == {True, False}
    assert min(sample.pressure_bar for sample in samples) >= PRESSURE_RECOVERY_BAR
    assert _longest_low_phase(samples, 60.0) < FLOW_TEMP_GRACE
    assert all(sample.return_temp_c < sample.flow_temp_c for sample in samples)
    # Höchstens 24 h bei 60 % der Nennleistung
    assert 0 < sum(sample.energy_kwh for sample in samples) < 24 * 60


@pytest.mark.test_id("TC-049")
def test_pressure_drop_crosses_limit_and_recovers() -> None:
    samples = _run(HeatingSimulation(random.Random(1), 600), _settings(), START, hours=1)
    pressures = [sample.pressure_bar for sample in samples]
    first_fault = next(i for i, value in enumerate(pressures) if value < MIN_PRESSURE_BAR)
    assert first_fault * STEP >= timedelta(minutes=5)
    assert any(value >= PRESSURE_RECOVERY_BAR for value in pressures[first_fault:])


@pytest.mark.test_id("TC-050")
def test_target_and_night_setback_change_the_flow_temperature() -> None:
    simulation = HeatingSimulation(random.Random(1), 0)
    _run(simulation, _settings(), START, hours=1)
    raised = _run(simulation, _settings(target_flow_temp_c=110.0), START, hours=1)
    assert _longest_low_phase(raised, 110.0) < FLOW_TEMP_GRACE
    assert abs(raised[-1].flow_temp_c - 110) < 4

    night = datetime(2026, 12, 30, 23, 0, tzinfo=UTC)
    lowered = _run(simulation, _settings(night_setback=SETBACK), night, hours=2)
    assert abs(lowered[-1].flow_temp_c - 52) < 4

    expected = {"21:59": 0, "22:00": 8, "00:00": 8, "05:29": 8, "05:30": 0}
    assert {time: setback_reduction(SETBACK, time) for time in expected} == expected


@pytest.mark.test_id("TC-051")
@pytest.mark.anyio
async def test_simulator_sends_only_for_registered_gateways(tmp_path: Path) -> None:
    store = EntityStore(tmp_path)
    store.seed()
    sent: list[tuple[str, dict[str, Any]]] = []
    result = PublishResult.REJECTED

    class FakePublisher:
        async def publish(self, topic: str, payload: bytes) -> PublishResult:
            sent.append((topic, json.loads(payload)))
            return result

    simulator = Simulator(
        store, FakePublisher(), timezone=ZoneInfo("Europe/Berlin"), fault_interval_s=0
    )
    await simulator.tick(START)
    assert sent == []

    backend_id = uuid.uuid4()
    gateway = store.find(GATEWAYS, "gateway-gaskessel")
    assert gateway is not None
    gateway.update_status(backend_id=backend_id)
    (tmp_path / "gateways/gateway-waermepumpe/entity.json").write_text("{kaputt")

    # Nicht zugestellter Verbrauch geht nicht verloren, sondern zählt zur nächsten Messung.
    for index in range(1, 4):
        await simulator.tick(START + index * STEP)
        result = PublishResult.CONFIRMED
    assert {topic for topic, _ in sent} == {f"gateways/{backend_id}/telemetry"}
    first, second, third = [payload["energy_kwh"] for _, payload in sent]
    assert second == pytest.approx(2 * first, abs=1e-4)
    assert third == pytest.approx(first, abs=1e-4)
