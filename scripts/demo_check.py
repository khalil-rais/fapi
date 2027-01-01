"""Prüft den laufenden Stack: Live-Daten, Befehlsbestätigung und Alarme.

Benötigt nur die Python-Standardbibliothek. Der Sollwert wird für die Prüfung kurz geändert und
danach zurückgesetzt. Aufruf: `python3 scripts/demo_check.py`
"""

import json
import os
import sys
import time
import urllib.request
from collections.abc import Callable
from typing import Any

API_URL = os.environ.get("API_URL", "http://127.0.0.1:8000") + "/api/v1"
API_KEY = os.environ.get("API_KEY", "dev-api-key")
SYSTEM_NAME = "Gaskessel"


def call(method: str, path: str, body: dict[str, Any] | None = None) -> Any:
    request = urllib.request.Request(
        API_URL + path,
        method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"X-API-Key": API_KEY, "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=10) as response:
        return json.load(response)


def wait_for(label: str, check: Callable[[], bool], timeout_s: float) -> None:
    deadline = time.monotonic() + timeout_s
    while not check():
        if time.monotonic() > deadline:
            sys.exit(f"FEHLER: {label} (nach {timeout_s:g} s)")
        time.sleep(1)
    print(f"OK: {label}", flush=True)


def set_target(system_id: str, target: float) -> None:
    command = call(
        "POST",
        f"/heating-systems/{system_id}/commands",
        {
            "command_type": "set_flow_temperature",
            "parameters": {"target_flow_temp_c": target},
            "issued_by": "demo-check",
        },
    )
    wait_for(
        f"Befehl bestätigt (Sollwert {target:g} °C)",
        lambda: call("GET", f"/commands/{command['id']}")["status"] == "acknowledged",
        15,
    )


def main() -> None:
    wait_for(
        "Beide Gateways senden Telemetrie",
        lambda: call("GET", "/gateways?status=online")["total"] >= 2,
        60,
    )
    systems = call("GET", "/heating-systems?limit=100")["items"]
    system = next((item for item in systems if item["name"] == SYSTEM_NAME), None)
    if system is None:
        sys.exit(f"FEHLER: Anlage {SYSTEM_NAME} nicht gefunden")

    original = system["target_flow_temp_c"]
    set_target(system["id"], original + 5)
    set_target(system["id"], original)

    # Der Simulator löst im Mittel alle 5 Minuten einen Druckabfall je Anlage aus.
    wait_for(
        "Druckabfall erkannt und Alarm automatisch aufgelöst",
        lambda: any(
            alert["rule_code"] == "low_pressure"
            for alert in call("GET", "/alerts?status=resolved&limit=100")["items"]
        ),
        float(os.environ.get("ALERT_TIMEOUT_SECONDS", "660")),
    )


if __name__ == "__main__":
    main()
