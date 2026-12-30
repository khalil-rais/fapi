# Technisches Handbuch: Kernkomponenten von ThermoPilot

**Dokumenttyp:** Technisches Handbuch  
**Projekt:** ThermoPilot (IoT-Heizungstelemetrie, Fehlererkennung & Fernoptimierung)  
**Ticket:** `fapi-2`, `fapi-3`  

---

## 1. Übersicht und Systemkontext

ThermoPilot verarbeitet kontinuierliche Sensordaten aus Heizungsanlagen, erkennt Störungen und sendet Optimierungsbefehle an IoT-Gateways zurück. Die zugrunde liegende Infrastruktur stützt sich auf drei zentrale Komponenten:

1. **FastAPI** – Anwendungs-Backend und REST-API-Schicht
2. **TimescaleDB** – Relationale Datenbank mit Zeitreihen-Erweiterung (PostgreSQL)
3. **Eclipse Mosquitto** – MQTT-Message-Broker für die IoT-Kommunikation

Jede Komponente erfüllt eine klar abgegrenzte Aufgabe im Gesamtsystem und wird als eigenständiger Container über `docker-compose.yml` betrieben.

> **Umsetzungsstand:** Die Kapitel 2 bis 5 beschreiben das Zielbild. Mit `fapi-2` sind das Grundgerüst, der Container-Stack, das JSON-Logging sowie `/health` und `/ready` umgesetzt (Kapitel 6 bis 10). Datenbankschema, `/api/v1/...`, Telemetrieverarbeitung, Alarme und Befehle folgen ab `fapi-3` (siehe `Umsetzungsschritte.md`).

---

## 2. FastAPI

### 2.1 Zweck
**FastAPI** ist ein modernes, asynchrones Python-Webframework auf Basis von **ASGI** (Starlette) und **Pydantic**. Es dient als zentrale Anwendungs- und Schnittstellenschicht des Backends.

### 2.2 Technische Kernmerkmale
- **Typsicherheit & Datenvalidierung:** Eingehende und ausgehende Datenstrukturen werden über Pydantic-Modelle definiert und zur Laufzeit automatisch validiert. Fehlerhafte Anfragen werden strukturiert mit HTTP `422 Unprocessable Entity` abgewiesen.
- **Automatische API-Dokumentation:** Aus den Python-Typannotationen generiert FastAPI automatisch eine OpenAPI-3-Spezifikation sowie interaktive Oberflächen (`/docs` via Swagger UI und `/redoc`).
- **Hohe Performance & Nebenläufigkeit:** Durch `async`/`await` eignet sich FastAPI besonders für I/O-lastige Aufgaben wie Datenbankabfragen und parallele Netzwerkkommunikation (REST und MQTT).
- **Dependency Injection:** Wiederkehrende Aufgaben wie Datenbank-Sessions, Authentifizierung (API-Key/JWT) und Konfiguration lassen sich modular und testbar einbinden.

### 2.3 Rolle in ThermoPilot
- Bereitstellung der versionierten REST-API unter `/api/v1/...` (Anlagenverwaltung, Telemetrie-Analysen, Alarme, Fernoptimierungsbefehle).
- Kapselung der Geschäftslogik in einer sauberen Schichtenarchitektur (API-, Service- und Repository-Layer).
- Verarbeitung eingehender MQTT-Telemetrie und Versand von Steuerbefehlen an Gateways.
- Bereitstellung von Observability-Endpunkten (`/health`, `/ready`) sowie strukturiertem JSON-Logging.

---

## 3. TimescaleDB

### 3.1 Zweck
**TimescaleDB** ist eine Open-Source-Erweiterung für **PostgreSQL**, die speziell für die effiziente Speicherung und Auswertung großer Mengen von Zeitreihendaten (Time-Series Data) entwickelt wurde.

### 3.2 Technische Kernmerkmale
- **Vollständige PostgreSQL-Kompatibilität:** Relationale Stammdaten (z. B. Gebäude, Heizungsanlagen, Gateways) und hochfrequente Sensordaten lassen sich in derselben Datenbank mit standardisiertem SQL verwalten und per `JOIN` verknüpfen.
- **Hypertables & Chunks:** Zeitreihentabellen werden als sogenannte *Hypertables* angelegt. TimescaleDB partitioniert diese intern automatisch nach Zeitintervallen in kleinere *Chunks*. Dadurch bleiben Schreib- und Lesezugriffe auch bei Millionen von Messpunkten performant.
- **Zeitreihenfunktionen (`time_bucket`):** Spezialisierte SQL-Funktionen ermöglichen schnelle zeitliche Aggregationen (z. B. 5-Minuten-, Stunden- oder Tagesmittelwerte).
- **Continuous Aggregates:** Materialisierte, inkrementell aktualisierte Sichten berechnen häufig benötigte Kennzahlen im Hintergrund vor, sodass Analyseabfragen nahezu verzögerungsfrei antworten.

### 3.3 Rolle in ThermoPilot
- **Relationale Daten:** Speicherung von Gebäuden, Heizungsanlagen, Gateways, Alarmen und Befehls-Audit-Logs (verwaltet über SQLAlchemy/SQLModel und Alembic-Migrationen).
- **Telemetriedaten:** Speicherung zeitgestempelter Messwerte (`flow_temp_c`, `return_temp_c`, `outdoor_temp_c`, `pressure_bar`, `energy_kwh`, `is_active`) in einer Hypertable mit Index auf `(heating_system_id, timestamp DESC)`.
- **Analysen:** Grundlage für zeitgruppierte Abfragen und Effizienz-/CO₂-Berichte.

---

## 4. Eclipse Mosquitto

### 4.1 Zweck
**Eclipse Mosquitto** ist ein schlanker, weit verbreiteter Open-Source-**MQTT-Broker** (Message Queuing Telemetry Transport). Er vermittelt Nachrichten zwischen verteilten IoT-Geräten (Gateways) und dem Backend nach dem **Publish/Subscribe-Prinzip**.

### 4.2 Technische Kernmerkmale
- **Entkopplung durch Publish/Subscribe:** Sender (*Publisher*) und Empfänger (*Subscriber*) kennen einander nicht direkt. Nachrichten werden über hierarchische Kanäle, sogenannte **Topics** (z. B. `gateways/{gateway_id}/telemetry`), ausgetauscht.
- **Geringer Overhead:** MQTT ist für ressourcenbeschränkte Geräte und instabile Netzwerkverbindungen optimiert und benötigt deutlich weniger Bandbreite als wiederholte HTTP-Anfragen.
- **Quality of Service (QoS):** Unterstützt definierte Zustellgarantien:
  - `QoS 0`: Höchstens einmal (*At most once* – Fire-and-Forget)
  - `QoS 1`: Mindestens einmal (*At least once* – mit Bestätigung)
  - `QoS 2`: Genau einmal (*Exactly once* – vierstufiger Handshake)
- **Bidirektionale Kommunikation:** Gateways können sowohl Daten senden als auch Befehle empfangen, ohne selbst einen offenen Netzwerk-Port nach außen anbieten zu müssen.

### 4.3 Rolle in ThermoPilot
- **Telemetrie-Eingang:** Gateways publizieren Messwerte auf `gateways/{gateway_id}/telemetry`; das Backend abonniert diese Topics und verarbeitet die Payloads.
- **Befehls-Ausgang („Auto-Pilot“):** Das Backend publiziert Optimierungsbefehle auf `gateways/{gateway_id}/commands`.
- **Befehls-Bestätigung:** Gateways melden den Ausführungsstatus über `gateways/{gateway_id}/commands/ack` an das Backend zurück.

---

## 5. Zusammenspiel der Komponenten

### 5.1 Telemetrie-Datenfluss (Eingehend)
```text
[IoT-Gateway] --(MQTT Publish)--> [Eclipse Mosquitto] --(MQTT Subscribe)--> [FastAPI Backend] --(SQL Insert)--> [TimescaleDB]
```
1. Ein Gateway im Heizungsraum sendet aktuelle Messwerte als JSON an Mosquitto.
2. Das FastAPI-Backend empfängt die Nachricht, validiert sie mit Pydantic und prüft Störungsregeln.
3. Die Messwerte (und eventuelle Alarme) werden in TimescaleDB persistiert.

### 5.2 Befehls-Datenfluss (Ausgehend)
```text
[Betreiber / API] --(HTTP POST)--> [FastAPI Backend] --(MQTT Publish)--> [Eclipse Mosquitto] --(MQTT Subscribe)--> [IoT-Gateway]
```
1. Ein Betreiber oder eine Optimierungsregel sendet einen Befehl per REST an FastAPI.
2. FastAPI protokolliert den Befehl in TimescaleDB (`pending`) und publiziert ihn über Mosquitto (`sent`).
3. Das Gateway wendet den Parameter an und sendet eine Bestätigung (`acknowledged`/`failed`) über Mosquitto zurück.

---

## 6. Betriebsübersicht (Docker Compose)

| Komponente | Service | Image | Port | Protokoll | Aufgabe im Stack |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **FastAPI** | `api` | Eigenes Image (`python:3.13-slim`) | `8000` | HTTP / REST | API, Geschäftslogik, MQTT-Client, Observability |
| **TimescaleDB** | `timescaledb` | `timescale/timescaledb:2.17.2-pg17` | `5432` | PostgreSQL Wire Protocol | Relationale Stammdaten & Zeitreihen-Hypertables |
| **Eclipse Mosquitto** | `mosquitto` | `eclipse-mosquitto:2.0` | `1883` | MQTT (TCP) | Nachrichtenvermittlung zwischen Gateways und Backend |

### 6.1 Startreihenfolge und Persistenz
- Alle Services besitzen einen Healthcheck. `api` startet erst, wenn `timescaledb` und `mosquitto` als *healthy* gelten.
- Die Daten liegen in den Volumes `timescaledb-data` und `mosquitto-data` und bleiben nach `docker compose down` erhalten.
- Der API-Container läuft mit einem Benutzer ohne Root-Rechte.

### 6.2 Bedienung

| Befehl | Wirkung |
| :--- | :--- |
| `docker compose up -d --build --wait` | Stack bauen, starten und auf *healthy* warten |
| `docker compose ps` | Status der Services anzeigen |
| `docker compose logs -f api` | Logs der API verfolgen |
| `docker compose down` | Stack stoppen, Daten bleiben erhalten |
| `docker compose down -v` | Stack stoppen und **alle Daten löschen** |

### 6.3 Sicherheitshinweis
Die Konfiguration ist nur für die lokale Entwicklung vorgesehen: Mosquitto erlaubt anonymen Zugriff ohne TLS, und die Datenbank verwendet ein Standardpasswort. Die Ports sind deshalb ausschließlich an `127.0.0.1` gebunden.

---

## 7. Projektstruktur

```text
app/
├── main.py            Anwendungsfabrik, Auf- und Abbau der Verbindungen
├── api/               HTTP-Endpunkte und Antwortmodelle
├── services/          Geschäftslogik
├── repositories/      Datenbankzugriffe
├── mqtt/              MQTT-Client
└── core/              Konfiguration und Logging
docker/mosquitto/      Broker-Konfiguration
tests/                 Unit-Tests
```

Die Aufrufrichtung ist `api` → `services` → `repositories` bzw. `mqtt`. Die Geschäftslogik kennt kein HTTP und lässt sich ohne laufende Infrastruktur testen.

---

## 8. Konfiguration

Die Konfiguration erfolgt über Umgebungsvariablen oder eine lokale `.env`-Datei (Vorlage: `.env.example`). Die `.env`-Datei wird nicht versioniert.

| Variable | Standardwert | Bedeutung |
| :--- | :--- | :--- |
| `LOG_LEVEL` | `INFO` | Minimale Stufe der ausgegebenen Logs |
| `POSTGRES_HOST` | `localhost` | Datenbank-Host |
| `POSTGRES_PORT` | `5432` | Datenbank-Port |
| `POSTGRES_USER` | `thermopilot` | Datenbank-Benutzer |
| `POSTGRES_PASSWORD` | `thermopilot` | Datenbank-Passwort |
| `POSTGRES_DB` | `thermopilot` | Datenbankname |
| `MQTT_HOST` | `localhost` | Broker-Host |
| `MQTT_PORT` | `1883` | Broker-Port |
| `READINESS_TIMEOUT_SECONDS` | `2` | Maximale Dauer der Datenbankprüfung in `/ready` |

Unter Docker Compose sind Hosts und interne Ports fest vorgegeben (`timescaledb:5432`, `mosquitto:1883`). `POSTGRES_PORT` und `MQTT_PORT` ändern dort nur den auf dem Host veröffentlichten Port.

---

## 9. Observability

### 9.1 Endpunkte

| Endpunkt | Prüfung | Antwort |
| :--- | :--- | :--- |
| `GET /health` | Der Prozess antwortet (Liveness) | `200` |
| `GET /ready` | Datenbank und MQTT-Broker sind erreichbar (Readiness) | `200` oder `503` |

`/ready` führt `SELECT 1` auf der Datenbank aus und wertet den Zustand der bestehenden MQTT-Verbindung aus. Beispiel bei ausgefallenem Broker (`503`):

```json
{"status": "not_ready", "checks": {"database": "ok", "mqtt": "unavailable"}}
```

### 9.2 Verhalten bei Ausfällen
- Die API startet auch ohne erreichbare Datenbank oder erreichbaren Broker und meldet dann `not_ready`.
- Die MQTT-Verbindung wird automatisch wiederhergestellt, mit Wartezeiten zwischen 1 und 30 Sekunden.
- Datenbankverbindungen werden vor der Nutzung geprüft und bei Bedarf neu aufgebaut.

### 9.3 Logging
Die API schreibt jeden Log-Eintrag, auch die von Uvicorn, als einzeiliges JSON-Objekt auf `stdout`. Zusätzliche Felder werden im Code über `extra={...}` ergänzt:

```json
{"timestamp": "2026-12-30T12:54:16.634050+00:00", "level": "INFO", "logger": "app.mqtt.client", "message": "MQTT connected", "host": "mosquitto", "port": 1883}
```

Fehler enthalten den Stacktrace im Feld `exception`.

---

## 10. Entwicklung und Qualitätssicherung

Voraussetzungen sind Docker und [uv](https://docs.astral.sh/uv/). Das Projekt benötigt Python 3.13 oder neuer; die genauen Paketversionen sind in `uv.lock` festgeschrieben.

| Befehl | Zweck |
| :--- | :--- |
| `uv sync` | Abhängigkeiten installieren |
| `uv run pytest` | Tests ausführen |
| `uv run ruff check .` | Linting |
| `uv run ruff format .` | Code formatieren |
| `uv run mypy` | Typprüfung (strict) |

Die Tests ersetzen Datenbank und Broker durch Attrappen und benötigen keinen laufenden Stack. Der FastAPI-`TestClient` verwendet `httpx2`, da Starlette die Nutzung mit `httpx` als veraltet markiert.

---

## 11. Datenbankzugriff und Schema-Migrationen (SQLAlchemy & Alembic)

Ab `fapi-3` werden das relationale Datenbankschema und die Datenbankschicht mit **SQLAlchemy** und **Alembic** umgesetzt.

### 11.1 SQLAlchemy
**SQLAlchemy** ist die Datenbankbibliothek für den Zugriff aus Python auf PostgreSQL bzw. TimescaleDB. Sie besteht aus zwei aufeinander aufbauenden Ebenen:

- **Core:** Eine SQL-Schicht, die Tabellen und Abfragen als Python-Objekte abbildet und daraus typsicheres SQL erzeugt.
- **ORM (Object-Relational Mapper):** Bildet Python-Klassen auf Datenbanktabellen und einzelne Tabellenzeilen auf Python-Objekte ab.

**Rolle in ThermoPilot:**
- **Single Source of Truth:** Die Python-Modelle definieren Tabellen, Spalten, Beziehungen und Indizes zentral.
- **Asynchroner Betrieb:** Über `sqlalchemy[asyncio]` und den Treiber `asyncpg` laufen Datenbankzugriffe nicht blockierend und passen zur asynchronen FastAPI-Architektur.
- **Sicherheit & Wartbarkeit:** Abfragen werden parametrisiert ausgeführt (Schutz vor SQL-Injection); der Zugriff bleibt in `app/repositories/` gekapselt.

### 11.2 Alembic
**Alembic** ist das offizielle **Datenbank-Migrationswerkzeug für SQLAlchemy** – vergleichbar mit einer Versionskontrolle für das Datenbankschema.

**Aufbau im Projekt:**
- **`alembic.ini` & `alembic/env.py`:** Verbinden Alembic über `Settings` mit der Datenbank und lesen `Base.metadata` aus den SQLAlchemy-Modellen.
- **`alembic/versions/`:** Enthält jede Schema-Änderung als eigene Python-Datei mit `upgrade()` (Änderung anwenden) und `downgrade()` (Änderung rückgängig machen).
- **Tabelle `alembic_version`:** Speichert in der Datenbank die ID der zuletzt angewendeten Migration.

**Typischer Ablauf:**
1. SQLAlchemy-Modelle anlegen oder anpassen.
2. Migration erzeugen: `uv run alembic revision --autogenerate -m "beschreibung"`
3. Generierte Datei prüfen (TimescaleDB-spezifische Befehle wie `create_hypertable(...)` ab `fapi-5` werden per `op.execute(...)` ergänzt).
4. Migration anwenden: `uv run alembic upgrade head` (bzw. zurückrollen mit `uv run alembic downgrade -1`).

### 11.3 Abgrenzung
- **TimescaleDB** ist die Datenbank (PostgreSQL mit Zeitreihen-Erweiterung).
- **SQLAlchemy** ist die Python-Bibliothek für Modelle und Datenbankzugriffe.
- **Alembic** ist das Migrationswerkzeug, das auf den SQLAlchemy-Modellen aufsetzt und Schema-Änderungen reproduzierbar einspielt.

