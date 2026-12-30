"""Reine Störungsregeln ohne Datenbankzugriff."""

from datetime import timedelta
from enum import Enum, auto

from app.models.enums import AlertRule, AlertSeverity

MIN_PRESSURE_BAR = 1.0
# Erst ab diesem Wert gilt der Druck als normal, damit Alarme am Grenzwert nicht flattern.
PRESSURE_RECOVERY_BAR = 1.1

FLOW_TEMP_TOLERANCE_K = 5.0
# Nach dem Start braucht der Wärmeerzeuger Zeit, um den Sollwert zu erreichen.
FLOW_TEMP_GRACE = timedelta(minutes=15)

SEVERITIES: dict[AlertRule, AlertSeverity] = {
    AlertRule.LOW_PRESSURE: AlertSeverity.CRITICAL,
    AlertRule.FLOW_TEMP_BELOW_TARGET: AlertSeverity.WARNING,
    AlertRule.GATEWAY_TIMEOUT: AlertSeverity.WARNING,
}


class Verdict(Enum):
    FAULT = auto()
    NORMAL = auto()
    # Keine Aussage möglich: Ein offener Alarm bleibt offen, ein neuer entsteht nicht.
    UNDECIDED = auto()


def check_pressure(pressure_bar: float) -> Verdict:
    if pressure_bar < MIN_PRESSURE_BAR:
        return Verdict.FAULT
    return Verdict.NORMAL if pressure_bar >= PRESSURE_RECOVERY_BAR else Verdict.UNDECIDED


def is_flow_temp_low(flow_temp_c: float, target_c: float) -> bool:
    return flow_temp_c < target_c - FLOW_TEMP_TOLERANCE_K


def check_flow_temp(
    *, flow_temp_c: float, target_c: float | None, is_active: bool, low_for: timedelta
) -> Verdict:
    """`low_for`: Dauer, seit der die Anlage aktiv ist und den Sollwert verfehlt."""
    if target_c is None:
        return Verdict.NORMAL
    if not is_active:
        return Verdict.UNDECIDED
    if not is_flow_temp_low(flow_temp_c, target_c):
        return Verdict.NORMAL
    return Verdict.FAULT if low_for >= FLOW_TEMP_GRACE else Verdict.UNDECIDED
