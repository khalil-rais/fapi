"""Gateway-Simulator: sendet Telemetrie für alle registrierten Gateways des Clients.

Start: `python -m client.simulator`. Befehle bestätigt der Client; er speichert neue Sollwerte in
der `entity.json` der Anlage, die der Simulator vor jeder Messung liest.
"""

import asyncio
import json
import logging
import random
import signal
import uuid
from datetime import UTC, datetime
from typing import Protocol
from zoneinfo import ZoneInfo

from app.core.logging import configure_logging
from app.mqtt.client import MqttClient, PublishResult
from client.config import SimulatorSettings
from client.schemas import GatewaySettings, GatewayStatus
from client.simulation import HeatingSimulation
from client.store import GATEWAYS, HEATING_SYSTEMS, Entity, EntityStore

logger = logging.getLogger(__name__)

# Nach einer Pause (z. B. Ruhezustand des Rechners) wird nicht die ganze Lücke nachgerechnet.
MAX_STEP_SECONDS = 60.0


class Publisher(Protocol):
    async def publish(self, topic: str, payload: bytes) -> PublishResult: ...


class Simulator:
    def __init__(
        self,
        store: EntityStore,
        publisher: Publisher,
        *,
        timezone: ZoneInfo,
        fault_interval_s: float,
        rng: random.Random | None = None,
    ) -> None:
        self._store = store
        self._publisher = publisher
        self._timezone = timezone
        self._fault_interval_s = fault_interval_s
        self._rng = rng or random.Random()
        self._simulations: dict[str, HeatingSimulation] = {}
        self._last_tick: datetime | None = None
        self._failing: set[str] = set()

    async def tick(self, now: datetime) -> None:
        elapsed = (now - self._last_tick).total_seconds() if self._last_tick else 0.0
        self._last_tick = now
        seconds = max(0.0, min(elapsed, MAX_STEP_SECONDS))
        for gateway in self._store.entities(GATEWAYS):
            try:
                await self._simulate(gateway, seconds, now)
            except Exception:  # Eine defekte Entität darf die übrigen nicht anhalten.
                logger.exception("Simulation step failed", extra={"gateway": gateway.name})

    async def _simulate(
        self, gateway: Entity[GatewaySettings, GatewayStatus], seconds: float, now: datetime
    ) -> None:
        current = gateway.read()
        if current.status.backend_id is None:  # Noch nicht registriert
            return
        system = self._store.find(HEATING_SYSTEMS, current.settings.heating_system)
        if system is None:
            raise LookupError(f"Heizungsanlage {current.settings.heating_system} fehlt.")
        settings = system.read().settings

        simulation = self._simulations.get(gateway.name)
        if simulation is None:
            simulation = HeatingSimulation(self._rng, self._fault_interval_s)
            self._simulations[gateway.name] = simulation
            logger.info("Simulating gateway", extra={"gateway": gateway.name})

        local = now.astimezone(self._timezone)
        had_fault = simulation.has_fault
        simulation.step(settings, seconds, local)
        if simulation.has_fault != had_fault:
            logger.info(
                "Pressure drop started" if simulation.has_fault else "Pressure drop ended",
                extra={"gateway": gateway.name},
            )
        await self._send(
            gateway.name,
            current.status.backend_id,
            simulation,
            {
                "timestamp": now.isoformat(),
                **simulation.measurement(settings, local),
            },
        )

    async def _send(
        self,
        name: str,
        backend_id: uuid.UUID,
        simulation: HeatingSimulation,
        payload: dict[str, object],
    ) -> None:
        result = await self._publisher.publish(
            f"gateways/{backend_id}/telemetry", json.dumps(payload).encode()
        )
        if result is PublishResult.CONFIRMED:
            simulation.mark_sent()
            if name in self._failing:
                self._failing.remove(name)
                logger.info("Telemetry delivery restored", extra={"gateway": name})
        elif name not in self._failing:  # Nur den Beginn eines Ausfalls melden
            self._failing.add(name)
            logger.warning("Telemetry not delivered", extra={"gateway": name})


async def run(settings: SimulatorSettings) -> None:
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for signal_number in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(signal_number, stop.set)

    mqtt_client = MqttClient(settings.mqtt_host, settings.mqtt_port)
    simulator = Simulator(
        EntityStore(settings.entities_dir),
        mqtt_client,
        timezone=ZoneInfo(settings.simulator_timezone),
        fault_interval_s=settings.simulator_fault_interval_seconds,
    )
    mqtt_client.start()
    try:
        while not stop.is_set():
            # Die Pause steht vorn, damit die MQTT-Verbindung vor der ersten Messung steht.
            try:
                await asyncio.wait_for(stop.wait(), settings.simulator_interval_seconds)
            except TimeoutError:
                await simulator.tick(datetime.now(UTC))
    finally:
        mqtt_client.stop()


if __name__ == "__main__":
    simulator_settings = SimulatorSettings()
    configure_logging(simulator_settings.log_level)
    asyncio.run(run(simulator_settings))
