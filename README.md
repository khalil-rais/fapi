# ThermoPilot

[![CI](https://github.com/khalil-rais/fapi/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/khalil-rais/fapi/actions/workflows/ci.yml)

Backend für vernetzte Heizungsanlagen: Es nimmt Telemetrie von IoT-Gateways über MQTT auf, erkennt Störungen, berechnet Effizienz- und CO₂-Kennzahlen und sendet Optimierungsbefehle zurück. Ein Simulator liefert Live-Daten, sodass die Demo ohne Hardware läuft.

**Technik:** Python 3.13, FastAPI, SQLAlchemy (async), TimescaleDB, Eclipse Mosquitto, Alembic, React, Bootstrap, Tailwind CSS, Docker Compose

```text
simulator ──(Telemetrie)──► Mosquitto ──► api ──► TimescaleDB
client ◄──(Befehle / Bestätigungen)──► Mosquitto ◄──► api ◄── REST ── Betreiber
```

## Schnellstart

Voraussetzung ist Docker mit Compose v2. Die Ports 8000, 8001, 5432 und 1883 müssen frei sein.

```bash
git clone https://github.com/khalil-rais/fapi.git
cd fapi
docker compose up -d --build --wait
```

Datenbankschema und Beispielanlagen werden automatisch angelegt. Danach erreichbar:

| Adresse | Inhalt |
| :--- | :--- |
| <http://localhost:8000> | Weboberfläche mit Messwerten, Gebäuden, Heizungssystemen, Gateways, Alarmen und Systemstatus (API-Key: `dev-api-key`) |
| <http://localhost:8000/docs> | API des Backends (API-Key: `dev-api-key`) |
| <http://localhost:8000/ready> | Zustand von Datenbank und Broker |
| <http://localhost:8001> | Weboberfläche für Gebäude, Anlagen und Gateways (UI-Schlüssel: `dev-ui-key`) |
| <http://localhost:8001/docs> | API des Clients (ein Schlüssel je Entität) |

**Linux:** Der Client schreibt mit der Benutzer-ID 1000. Weicht deine ab (`id -u`), führe vor dem Start `chmod 777 client/entities` aus.

**Eigene Werte:** `cp .env.example .env` und anpassen. Wer `API_KEY` ändert, muss auch `BACKEND_API_KEY` in den `.env`-Dateien unter `client/entities/` anpassen.

## Demo

1. **Live-Daten:** Beide Gateways stehen nach wenigen Sekunden auf `online`.

   ```bash
   curl -H "X-API-Key: dev-api-key" "http://localhost:8000/api/v1/gateways"
   ```

2. **Befehl senden:** ID der Anlage ermitteln und den Vorlauf-Sollwert ändern.

   ```bash
   curl -H "X-API-Key: dev-api-key" "http://localhost:8000/api/v1/heating-systems"

   curl -X POST -H "X-API-Key: dev-api-key" -H "Content-Type: application/json" \
     "http://localhost:8000/api/v1/heating-systems/<id>/commands" \
     -d '{"command_type":"set_flow_temperature","parameters":{"target_flow_temp_c":70},"issued_by":"demo"}'
   ```

3. **Audit-Log:** Der Befehl ist `acknowledged`, der Vorlauf steigt in den folgenden Minuten.

   ```bash
   curl -H "X-API-Key: dev-api-key" "http://localhost:8000/api/v1/commands"
   ```

4. **Alarme:** Nach etwa 3 bis 8 Minuten simuliert eine Anlage einen Druckabfall. Der Alarm löst sich rund zwei Minuten später von selbst auf.

   ```bash
   curl -H "X-API-Key: dev-api-key" "http://localhost:8000/api/v1/alerts"
   ```

`python3 scripts/demo_check.py` prüft diesen Ablauf automatisch.

**Beenden:** `docker compose down` behält die Daten, `docker compose down -v` löscht die Datenbank. Der Simulator schreibt dauerhaft Daten; `docker compose stop simulator` hält nur ihn an.

## Entwicklung

Zusätzlich wird [uv](https://docs.astral.sh/uv/) benötigt.

```bash
uv sync
docker compose up -d --wait timescaledb mosquitto
uv run alembic upgrade head
uv run pytest
```

Ohne laufende Dienste werden die Integrationstests übersprungen. Vor einem Pull Request:

```bash
uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest
```

Die Weboberflächen liegen in `app/ui` (Backend) und `client/ui` (Client). Zum Entwickeln brauchen sie Node.js 24, jeweils im Ordner: `npm ci && npm run dev`. Für den Betrieb baut Docker sie mit.

Die [CI](.github/workflows/ci.yml) führt dieselben Prüfungen aus und startet zusätzlich die komplette Demo.

## Projektstruktur

| Pfad | Inhalt |
| :--- | :--- |
| `app/` | Backend: `api/` → `services/` → `repositories/`, Weboberfläche (`ui/`) |
| `client/` | Anlagenseite: Entitäten, Client-API, Weboberfläche (`ui/`) und Simulator |
| `alembic/` | Datenbankmigrationen |
| `tests/` | Unit- und Integrationstests |
| `scripts/` | Prüfung des laufenden Stacks |

## Dokumentation

- [Funktionale Anforderungen](Funktionale_Anforderungen.md)
- [Architekturentscheidungen](docs/architecture.md)
- [Technisches Handbuch](docs/Technologie_Handbuch.md)
- [Test-Dokumentation](docs/Test_Dokumentation.md)

## Einschränkungen

Das Projekt ist eine Demo und nicht für den Produktivbetrieb ausgelegt: Der Broker erlaubt anonymen Zugriff ohne TLS, die Standardschlüssel sind öffentlich bekannt, und die CO₂-Faktoren sind unbelegte Annahmen. Alle Ports sind deshalb nur lokal erreichbar.
