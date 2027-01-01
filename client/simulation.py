"""Vereinfachtes Anlagenmodell ohne Ein- und Ausgabe."""

import math
import random
from datetime import datetime

from client.schemas import HeatingSystemSettings, NightSetback

DEFAULT_TARGET_C = 50.0
AMBIENT_TEMP_C = 25.0
# Der Wärmeerzeuger schaltet um den Sollwert herum mit dieser Hysterese.
HYSTERESIS_K = 3.0
HEATING_OVERSHOOT_K = 10.0
HEATING_TIME_CONSTANT_S = 240.0
COOLING_TIME_CONSTANT_S = 1200.0

NORMAL_PRESSURE_BAR = 1.6
FAULT_PRESSURE_BAR = 0.7
PRESSURE_CHANGE_BAR_PER_S = 0.02
FAULT_DURATION_S = 120.0

LOAD_FACTOR = 0.6
# Bei Wärmepumpen zählt der aufgenommene Strom, nicht die erzeugte Wärme.
HEAT_PUMP_COP = 3.5


def setback_reduction(setback: NightSetback | None, local_time: str) -> float:
    """Absenkung in Kelvin zur Ortszeit `HH:MM`; das Fenster darf über Mitternacht gehen."""
    if setback is None or not setback.enabled:
        return 0.0
    start, end = setback.start_time, setback.end_time
    if start is None or end is None or setback.reduction_k is None:
        return 0.0
    if start <= end:
        active = start <= local_time < end
    else:
        active = local_time >= start or local_time < end
    return setback.reduction_k if active else 0.0


def _approach(value: float, goal: float, seconds: float, time_constant: float) -> float:
    return goal + (value - goal) * math.exp(-seconds / time_constant)


class HeatingSimulation:
    def __init__(self, rng: random.Random, fault_interval_s: float) -> None:
        self._rng = rng
        self._fault_interval_s = fault_interval_s
        self._until_fault_s = self._next_fault()
        self._fault_remaining_s = 0.0
        self._flow_temp_c: float | None = None
        self._pressure_bar = NORMAL_PRESSURE_BAR
        self._is_active = True
        # Verbrauch seit der letzten erfolgreich gesendeten Messung.
        self._energy_kwh = 0.0

    @property
    def has_fault(self) -> bool:
        return self._fault_remaining_s > 0

    def _next_fault(self) -> float:
        if self._fault_interval_s == 0:
            return math.inf
        return self._fault_interval_s * self._rng.uniform(0.5, 1.5)

    def step(self, settings: HeatingSystemSettings, seconds: float, local: datetime) -> None:
        self._step_temperature(settings, seconds, local)
        self._step_pressure(seconds)
        if self._is_active:
            power_kw = settings.nominal_power_kw * LOAD_FACTOR
            if settings.system_type == "heat_pump":
                power_kw /= HEAT_PUMP_COP
            self._energy_kwh += power_kw * seconds / 3600

    def _step_temperature(
        self, settings: HeatingSystemSettings, seconds: float, local: datetime
    ) -> None:
        target = settings.target_flow_temp_c or DEFAULT_TARGET_C
        target -= setback_reduction(settings.night_setback, local.strftime("%H:%M"))
        if self._flow_temp_c is None:
            self._flow_temp_c = target - HYSTERESIS_K
        if self._flow_temp_c <= target - HYSTERESIS_K:
            self._is_active = True
        elif self._flow_temp_c >= target + HYSTERESIS_K:
            self._is_active = False
        if self._is_active:
            goal, time_constant = target + HEATING_OVERSHOOT_K, HEATING_TIME_CONSTANT_S
        else:
            goal, time_constant = AMBIENT_TEMP_C, COOLING_TIME_CONSTANT_S
        self._flow_temp_c = _approach(self._flow_temp_c, goal, seconds, time_constant)

    def _step_pressure(self, seconds: float) -> None:
        if self.has_fault:
            self._fault_remaining_s -= seconds
        else:
            self._until_fault_s -= seconds
            if self._until_fault_s <= 0:
                self._fault_remaining_s = FAULT_DURATION_S
                self._until_fault_s = self._next_fault()
        goal = FAULT_PRESSURE_BAR if self.has_fault else NORMAL_PRESSURE_BAR
        change = PRESSURE_CHANGE_BAR_PER_S * seconds
        self._pressure_bar += max(-change, min(change, goal - self._pressure_bar))

    def measurement(self, settings: HeatingSystemSettings, local: datetime) -> dict[str, float]:
        flow = self._flow_temp_c if self._flow_temp_c is not None else AMBIENT_TEMP_C
        spread = 6.0 if settings.system_type == "heat_pump" else 15.0
        if not self._is_active:
            spread /= 3
        # Tagesgang im Winter: am kältesten gegen 4 Uhr, am wärmsten gegen 16 Uhr.
        hour = local.hour + local.minute / 60
        outdoor = 3.0 - 4.0 * math.cos((hour - 4) / 24 * 2 * math.pi)
        return {
            "flow_temp_c": round(flow + self._rng.uniform(-0.2, 0.2), 2),
            "return_temp_c": round(flow - spread + self._rng.uniform(-0.2, 0.2), 2),
            "outdoor_temp_c": round(outdoor + self._rng.uniform(-0.1, 0.1), 2),
            "pressure_bar": round(self._pressure_bar + self._rng.uniform(-0.01, 0.01), 3),
            "energy_kwh": round(self._energy_kwh, 5),
            "is_active": self._is_active,
        }

    def mark_sent(self) -> None:
        self._energy_kwh = 0.0
