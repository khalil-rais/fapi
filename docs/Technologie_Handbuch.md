# Technisches Handbuch: Kernkomponenten von ThermoPilot

**Dokumenttyp:** Technisches Handbuch  
**Projekt:** ThermoPilot (IoT-Heizungstelemetrie, Fehlererkennung & Fernoptimierung)  
**Ticket:** `fapi-2`, `fapi-3`, `fapi-4`, `fapi-5`, `fapi-6`, `fapi-7`, `fapi-8`, `fapi-9`, `fapi-10`, `fapi-11`, `fapi-19`, `fapi-20`, `fapi-21`  

---

## 1. Übersicht und Systemkontext

ThermoPilot verarbeitet kontinuierliche Sensordaten aus Heizungsanlagen, erkennt Störungen und sendet Optimierungsbefehle an IoT-Gateways zurück. Die zugrunde liegende Infrastruktur stützt sich auf drei zentrale Komponenten:

1. **FastAPI** – Anwendungs-Backend und REST-API-Schicht
2. **TimescaleDB** – Relationale Datenbank mit Zeitreihen-Erweiterung (PostgreSQL)
3. **Eclipse Mosquitto** – MQTT-Message-Broker für die IoT-Kommunikation

Jede Komponente erfüllt eine klar abgegrenzte Aufgabe im Gesamtsystem und wird als eigenständiger Container über `docker-compose.yml` betrieben.

> **Umsetzungsstand:** Die Kapitel 2 bis 5 beschreiben das Zielbild. Umgesetzt sind bisher (Kapitel 6 bis 20):
>
> - **`fapi-2`:** Grundgerüst, Container-Stack, JSON-Logging sowie `/health` und `/ready`
> - **`fapi-3`:** Datenbankschema, Alembic-Migrationen, versioniertes Routing unter `/api/v1` und API-Key-Authentifizierung
> - **`fapi-4`:** Anlagen- und Gateway-Verwaltung (CRUD, Archivierung, Filter, Paginierung sowie Unit- und Integrationstests)
> - **`fapi-5`:** Telemetrieaufnahme über MQTT mit Validierung, Idempotenz und Speicherung in einer Hypertable
> - **`fapi-6`:** Zeitgruppierte Telemetrie-Abfragen sowie Effizienz- und CO₂-Berichte über die REST-API
> - **`fapi-7`:** Störungserkennung mit Alarm-Lebenszyklus und Gateway-Überwachung
> - **`fapi-8`:** Fernoptimierung über MQTT-Befehle mit Statusverfolgung und Audit-Log
> - **Client-Container:** Gebäude, Heizungsanlagen und Gateways auf der Anlagenseite (Kapitel 17)
> - **`fapi-9`:** Simulator mit laufender Telemetrie und Störungen, automatische Migrationen beim Start
> - **`fapi-10`:** CI-Pipeline, `README.md` und Architekturentscheidungen (`docs/architecture.md`)
> - **`fapi-11`:** Weboberfläche des Clients zum Verwalten der Entitäten (Kapitel 19)
> - **`fapi-19`:** Horizontales Menü mit Backend-Metadaten, Änderungen der Weboberfläche gehen direkt an das Backend, Archivierung von Gateways
> - **`fapi-20`:** Weboberfläche des Backends mit Messwerten, Diagrammen und Alarmen (Kapitel 20)
> - **`fapi-21`:** Menüpunkte „Observability“, „Gebäude“, „Heizungssysteme“ und „Gateways“ in der Weboberfläche des Backends (Kapitel 20)
>
> Continuous Aggregates (Kapitel 3.2) werden bisher nicht eingesetzt.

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
| **FastAPI** | `api` | Eigenes Image (`python:3.13-slim`) | `8000` | HTTP / REST | API, Geschäftslogik, MQTT-Client, Observability und Weboberfläche (siehe Kapitel 20) |
| **TimescaleDB** | `timescaledb` | `timescale/timescaledb:2.17.2-pg17` | `5432` | PostgreSQL Wire Protocol | Relationale Stammdaten & Zeitreihen-Hypertables |
| **Eclipse Mosquitto** | `mosquitto` | `eclipse-mosquitto:2.0` | `1883` | MQTT (TCP) | Nachrichtenvermittlung zwischen Gateways und Backend |
| **Client** | `client` | Eigenes Image (`client/Dockerfile`) | `8001` | HTTP / REST, MQTT | Entitäten der Anlagenseite (siehe Kapitel 17) und Weboberfläche (siehe Kapitel 19) |
| **Simulator** | `simulator` | Wie `client` | – | MQTT | Simulierte Telemetrie und Störungen (siehe Kapitel 18) |
| **Migration** | `migrate` | Wie `api` | – | PostgreSQL | Aktualisiert das Schema und beendet sich |

### 6.1 Startreihenfolge und Persistenz
- Alle dauerhaften Services außer `simulator` besitzen einen Healthcheck.
- Reihenfolge: `timescaledb` → `migrate` → `api` (benötigt auch `mosquitto`) → `client` → `simulator`.
- Die Daten liegen in den Volumes `timescaledb-data` und `mosquitto-data` und bleiben nach `docker compose down` erhalten.
- API- und Client-Container laufen mit einem Benutzer ohne Root-Rechte.

### 6.2 Bedienung

| Befehl | Wirkung |
| :--- | :--- |
| `docker compose up -d --build --wait` | Stack bauen, starten und auf *healthy* warten |
| `docker compose stop simulator` | Simulierte Telemetrie anhalten |
| `docker compose ps` | Status der Services anzeigen |
| `docker compose logs -f api` | Logs der API verfolgen |
| `docker compose down` | Stack stoppen, Daten bleiben erhalten |
| `docker compose down -v` | Stack stoppen und **alle Daten löschen** |

**Migrationen:** Der Service `migrate` führt bei `docker compose up` automatisch `alembic upgrade head` aus. Schlägt das fehl, startet die API nicht; die Ursache zeigt `docker compose logs migrate`. Nach einer neuen Migration ist `docker compose up -d --build` nötig. Ohne Container geht weiterhin `uv run alembic upgrade head`.

**Nach `docker compose down -v`:** Der Client registriert seine Entitäten beim nächsten Start neu.

### 6.3 Sicherheitshinweis
Die Konfiguration ist nur für die lokale Entwicklung vorgesehen: Mosquitto erlaubt anonymen Zugriff ohne TLS, und für Datenbankpasswort und API-Key gelten öffentlich bekannte Standardwerte. Die Ports sind deshalb ausschließlich an `127.0.0.1` gebunden.

---

## 7. Projektstruktur

```text
app/
├── main.py            Anwendungsfabrik, Exception-Handler, Auf- und Abbau der Verbindungen
├── api/               HTTP-Endpunkte
│   └── v1/            Versionierte, geschützte API (buildings, heating_systems, gateways, analytics, alerts, commands, meta)
├── schemas/           Pydantic-Modelle für Request-Validierung und Response-Serialisierung
├── services/          Geschäftslogik, fachliche Prüfungen und Domänen-Exceptions
├── repositories/      Datenbankzugriffe (SQLAlchemy-Abfragen und Transaktionen)
├── models/            SQLAlchemy-Modelle und Enums
├── db/                Deklarative Basis und Datenbank-Sessions
├── mqtt/              MQTT-Client mit Subscriptions und automatischem Reconnect
├── core/              Konfiguration, Logging und Authentifizierung
└── ui/                Weboberfläche mit React und Bootstrap (siehe Kapitel 20)
client/                Client-Container der Anlagenseite (siehe Kapitel 17)
└── ui/                Weboberfläche mit React und Tailwind (siehe Kapitel 19)
scripts/               Prüfung des laufenden Stacks (`demo_check.py`)
.github/workflows/     CI-Pipeline
alembic/versions/      Datenbankmigrationen
docker/mosquitto/      Broker-Konfiguration
tests/                 Unit- und Integrationstests
```

### 7.1 Zusammenspiel von `api/`, `schemas/`, `services/` und `repositories/`

Jede HTTP-Anfrage durchläuft vier klar getrennte Schichten:

```text
HTTP Request
   │
   ▼
[api/]           Nimmt Request entgegen, prüft Query-/Pfadparameter und Auth
   │  (validiert über schemas/*Create / *Update)
   ▼
[services/]      Prüft Geschäftsregeln (z. B. Existenz von Gebäude/Anlage, doppelte Seriennummer)
   │  (ruft über Protocol-Schnittstellen auf)
   ▼
[repositories/]  Führt SQLAlchemy-Abfragen (SELECT, INSERT, UPDATE, Filter, Paginierung) aus
   │  (arbeitet mit models/*)
   ▼
TimescaleDB
   │
   ▼
[api/]           Wandelt SQLAlchemy-Modelle über schemas/*Read (inkl. PaginatedResponse) in JSON um
```

**Aufgaben der einzelnen Ordner:**
- **`schemas/` (Datenvertrag nach außen):** Enthält Pydantic-Modelle (`*Create`, `*Update`, `*Read`, `PaginatedResponse[T]`). Sie trennen das externe API-Format strikt vom internen Datenbankmodell (`models/`), validieren Eingaben (z. B. `nominal_power_kw > 0`) und steuern die JSON-Ausgabe.
- **`api/` (HTTP-Schicht):** Definiert Routen, Statuscodes (`201`, `200`, `404`, `409`), Query-Filter (`limit`, `offset`, `city`, `system_type`, `status`) und verdrahtet die Dependencies (`get_db_session` → Repository → Service). Sie enthält keine Datenbankabfragen und keine Geschäftslogik.
- **`services/` (Geschäftslogik):** Kapselt fachliche Regeln, z. B. dass eine Heizungsanlage nur für ein existierendes Gebäude angelegt werden darf oder dass eine Gateway-Seriennummer eindeutig sein muss. Bei Verstößen werden fachliche Exceptions (`NotFoundError`, `ConflictError`) ausgelöst, die `app/main.py` zentral auf HTTP `404` bzw. `409` abbildet. Services arbeiten gegen `Protocol`-Schnittstellen statt direkt gegen SQLAlchemy-Sessions – dadurch lassen sie sich in Unit-Tests mit einfachen In-Memory-Attrappen ohne laufende Datenbank testen.
- **`repositories/` (Persistenzschicht):** Kapselt alle SQLAlchemy-Operationen (`create`, `get`, `list`, `update`) auf einer `AsyncSession`. Nur diese Schicht kennt SQL-Filter (`WHERE`, `ILIKE`, `LIMIT`/`OFFSET`) und `commit()`/`refresh()`.

MQTT-Nachrichten nutzen dieselben Schichten. Statt `api/` ist hier `mqtt/` der Eingang, `app/main.py` verbindet beide (siehe Kapitel 13).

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
| `GATEWAY_TIMEOUT_MINUTES` | `5` | Zeit ohne Telemetrie, nach der ein Gateway als ausgefallen gilt |
| `GATEWAY_CHECK_INTERVAL_SECONDS` | `30` | Abstand zwischen zwei Gateway-Prüfungen |
| `SIMULATOR_INTERVAL_SECONDS` | `5` | Sendeintervall des Simulators |
| `SIMULATOR_FAULT_INTERVAL_SECONDS` | `300` | Mittlerer Abstand der Störungen je Anlage, `0` schaltet sie ab |
| `SIMULATOR_TIMEZONE` | `Europe/Berlin` | Ortszeit für Tagesgang und Nachtabsenkung |
| `API_KEY` | `dev-api-key` | Schlüssel für `/api/v1`; außerhalb der lokalen Entwicklung zwingend ändern |
| `UI_API_KEY` | `dev-ui-key` | Schlüssel für die Weboberfläche des Clients; leer sperrt sie |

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
- Telemetrie kann bei Ausfällen verloren gehen (siehe Kapitel 13.5).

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
| `uv run alembic check` | Prüfen, ob Modelle und Datenbankschema übereinstimmen (benötigt laufende Datenbank) |

Die Unit-Tests ersetzen Datenbank und Broker durch Attrappen und benötigen keinen laufenden Stack. Die Integrationstests (`tests/test_*_integration.py`) laufen gegen TimescaleDB mit aktuellem Schema und werden übersprungen, wenn die Datenbank nicht erreichbar ist. Der Weg über den MQTT-Broker ist für Befehle und Telemetrie automatisiert getestet. Der FastAPI-`TestClient` verwendet `httpx2`, da Starlette die Nutzung mit `httpx` als veraltet markiert.

### 10.1 CI-Pipeline
Der GitHub-Actions-Workflow `.github/workflows/ci.yml` läuft bei jedem Pull Request, bei Pushes auf `main` und auf Knopfdruck. Die drei Jobs laufen parallel:

| Job | Prüft |
| :--- | :--- |
| Linting und Typprüfung | `uv.lock` aktuell, `ruff check`, `ruff format --check`, `mypy` |
| Unit- und Integrationstests | Migrationen auf leerer Datenbank, `alembic check`, `pytest` gegen TimescaleDB und Mosquitto |
| Demo mit Docker Compose | Baut alle Images samt beiden Weboberflächen, startet den gesamten Stack und führt `scripts/demo_check.py` aus |

- `REQUIRE_INTEGRATION=1` verhindert, dass Integrationstests bei fehlenden Diensten still übersprungen werden.
- Die Actions sind auf Commit-SHAs festgelegt. Aktualisierungen erfolgen bewusst von Hand.
- Secrets sind nicht nötig, die CI nutzt die Standardwerte der lokalen Entwicklung.

---

## 11. Datenbankzugriff und Schema-Migrationen (SQLAlchemy & Alembic)

Das relationale Datenbankschema und die Datenbankschicht sind mit **SQLAlchemy** und **Alembic** umgesetzt (`fapi-3`).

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
3. Generierte Datei prüfen (TimescaleDB-spezifische Befehle wie `create_hypertable(...)` werden per `op.execute(...)` ergänzt, siehe `0002_telemetry_hypertable`).
4. Migration anwenden: `uv run alembic upgrade head` (bzw. zurückrollen mit `uv run alembic downgrade -1`).

### 11.3 Abgrenzung
- **TimescaleDB** ist die Datenbank (PostgreSQL mit Zeitreihen-Erweiterung).
- **SQLAlchemy** ist die Python-Bibliothek für Modelle und Datenbankzugriffe.
- **Alembic** ist das Migrationswerkzeug, das auf den SQLAlchemy-Modellen aufsetzt und Schema-Änderungen reproduzierbar einspielt.

### 11.4 Datenbankschema
Die Migration `0001_initial_schema` legt die fünf relationalen Tabellen an, `0002_telemetry_hypertable` ergänzt die Zeitreihentabelle `telemetry`. `0003_alert_deduplication` erweitert `alerts` um `gateway_id` und den eindeutigen Index für offene Alarme, `0004_gateway_archive` ergänzt `gateways` um `is_archived`:

| Tabelle | Inhalt | Verweist auf |
| :--- | :--- | :--- |
| `buildings` | Gebäude mit Adresse und Archivstatus | – |
| `heating_systems` | Heizungsanlagen mit Typ, Nennleistung und Vorlauf-Solltemperatur | `buildings` |
| `gateways` | IoT-Gateways mit Seriennummer, Status, Firmware, `last_seen_at` und Archivstatus | `heating_systems` |
| `alerts` | Alarme mit Regelcode, Schweregrad, Status und Zeitpunkten | `heating_systems`, `gateways` (optional) |
| `commands` | Befehle mit JSONB-Payload, Status und Zeitpunkten | `heating_systems`, `gateways` |
| `telemetry` | Zeitgestempelte Messwerte (Hypertable, siehe Kapitel 13.4) | `heating_systems`, `gateways` |

```text
buildings 1 ── n heating_systems 1 ─┬─ n gateways 1 ─┬─ n commands
                                    │                └─ n telemetry
                                    ├─ n alerts
                                    ├─ n commands
                                    └─ n telemetry
```

**Wertebereiche (PostgreSQL-Enums):**

| Enum | Werte |
| :--- | :--- |
| `system_type` | `gas`, `heat_pump`, `district_heating`, `hybrid` |
| `gateway_status` | `online`, `offline` |
| `alert_severity` | `warning`, `critical` |
| `alert_status` | `active`, `acknowledged`, `resolved` |
| `command_status` | `pending`, `sent`, `acknowledged`, `failed` |

**Konventionen:**
- Primärschlüssel sind UUIDs (Ausnahme: `telemetry` mit `(heating_system_id, timestamp)`), Zeitstempel werden mit Zeitzone gespeichert.
- Namen von Constraints und Indizes folgen einem festen Schema (`pk_`, `fk_`, `uq_`, `ix_`), damit Migrationen sie eindeutig ansprechen können.
- Standardwerte wie UUIDs, Zeitstempel und Anfangsstatus setzt SQLAlchemy, nicht die Datenbank. Bei direkten SQL-Inserts müssen sie angegeben werden.
- Fremdschlüssel verwenden `ON DELETE CASCADE`: Das Löschen eines Gebäudes entfernt auch alle zugehörigen Anlagen, Gateways, Alarme, Befehle und Messwerte. Für den Normalfall ist deshalb die Archivierung über `is_archived` vorgesehen.

**Indizes:**

| Tabelle | Indizierte Spalten |
| :--- | :--- |
| `buildings` | `is_archived` |
| `heating_systems` | `building_id`; `system_type`; `is_archived` |
| `gateways` | `heating_system_id`; `status`; `serial_number` (eindeutig, nur nicht archivierte) |
| `alerts` | `(heating_system_id, status)`; `(heating_system_id, rule_code, status)`; `(heating_system_id, rule_code, gateway_id)` (eindeutig, nur offene Alarme) |
| `commands` | `(heating_system_id, created_at)`; `(gateway_id, status)` |
| `telemetry` | `(heating_system_id, timestamp DESC)`; `timestamp DESC` (von TimescaleDB angelegt) |

### 11.5 Datenbank-Sessions
Die Anwendung erzeugt beim Start eine Session-Factory. Endpunkte erhalten über die Dependency `get_db_session` (`app/db/session.py`) eine eigene Session pro Anfrage. Sie wird am Ende automatisch geschlossen, ein `commit()` muss jedoch explizit erfolgen.

---

## 12. Versionierte API und Authentifizierung

### 12.1 Endpunkte

| Endpunkt | API-Key nötig | Zweck |
| :--- | :--- | :--- |
| `GET /api/v1/meta` | Ja | Name des Dienstes und API-Version |
| `POST /api/v1/buildings`, `GET /api/v1/buildings`, `GET/PATCH /api/v1/buildings/{id}`, `POST /api/v1/buildings/{id}/archive` | Ja | Gebäude-CRUD, Filter (`city`, `is_archived`), Paginierung und Archivierung |
| `POST /api/v1/heating-systems`, `GET /api/v1/heating-systems`, `GET/PATCH /api/v1/heating-systems/{id}`, `POST /api/v1/heating-systems/{id}/archive` | Ja | Heizungsanlagen-CRUD, Filter (`building_id`, `system_type`, `is_archived`), Paginierung und Archivierung |
| `POST /api/v1/gateways`, `GET /api/v1/gateways`, `GET/PATCH /api/v1/gateways/{id}`, `POST /api/v1/gateways/{id}/archive` | Ja | Gateway-Provisionierung, Status-/Firmware-Updates, Filter (`heating_system_id`, `status`, `is_archived`), Paginierung und Archivierung |
| `GET /api/v1/heating-systems/{id}/telemetry` | Ja | Rohe oder zeitgruppierte Messwerte (siehe Kapitel 14.1) |
| `GET /api/v1/heating-systems/{id}/efficiency` | Ja | Effizienz- und CO₂-Bericht (siehe Kapitel 14.2) |
| `GET /api/v1/alerts`, `GET /api/v1/alerts/{id}`, `POST /api/v1/alerts/{id}/acknowledge` | Ja | Alarme auflisten, abrufen und bestätigen (siehe Kapitel 15.4) |
| `POST /api/v1/heating-systems/{id}/commands`, `GET /api/v1/commands`, `GET /api/v1/commands/{id}` | Ja | Befehle senden und Audit-Log abfragen (siehe Kapitel 16) |
| `GET /health`, `GET /ready` | Nein | Observability (siehe Kapitel 9) |
| `GET /docs`, `GET /redoc`, `GET /openapi.json` | Nein | API-Dokumentation |

Die Listen-Endpunkte für Gebäude, Heizungsanlagen, Gateways, Alarme und Befehle liefern einheitlich das Format `PaginatedResponse` (`items`, `total`, `limit`, `offset`). Gebäude, Heizungsanlagen und Gateways werden über `POST .../archive` archiviert statt gelöscht, damit zugehörige Daten und Audit-Logs erhalten bleiben.

Ein archiviertes Gateway nimmt keine Befehle an (`409`), seine Telemetrie wird verworfen, und es löst keinen Ausfallalarm aus. Seine Seriennummer ist wieder frei: Dasselbe Gerät lässt sich als neues Gateway anlegen.

### 12.2 API-Key
Alle Endpunkte unter `/api/v1` erwarten den Header `X-API-Key`. Der Schutz ist zentral am Router in `app/api/v1/router.py` hinterlegt und gilt damit automatisch für jeden dort eingebundenen Endpunkt.

```bash
curl -H "X-API-Key: dev-api-key" http://localhost:8000/api/v1/meta
```

```json
{"service": "ThermoPilot", "api_version": "v1"}
```

Bei fehlendem oder falschem Schlüssel antwortet die API mit `401`. In der Swagger-Oberfläche unter `/docs` wird der Schlüssel über **Authorize** hinterlegt.

Es gibt einen gemeinsamen Schlüssel für alle Aufrufer. Benutzerkonten und Rollen sind nicht vorgesehen.

---

## 13. Telemetrieaufnahme über MQTT

### 13.1 Ablauf

```text
Gateway ──► Mosquitto ──► mqtt/client.py ──► services/telemetry.py ──► repositories/telemetry.py ──► TimescaleDB
                          (paho-Thread)      (asyncio-Event-Loop)
```

1. Beim Start abonniert das Backend `gateways/+/telemetry` mit QoS 1. Das `+` steht für eine beliebige Gateway-ID. Nach einem Verbindungsabbruch wird das Abonnement automatisch erneuert.
2. Der MQTT-Client läuft in einem eigenen Thread. `app/main.py` übergibt jede Nachricht mit `asyncio.run_coroutine_threadsafe` an die Event-Loop der Anwendung und öffnet dafür eine eigene Datenbank-Session.
3. `TelemetryService` liest die Gateway-ID aus dem Topic, validiert die Nachricht und sucht das Gateway.
4. `TelemetryRepository` speichert den Messwert und aktualisiert das Gateway in einer Transaktion.
5. `AlertService` wertet neu gespeicherte Messwerte auf Störungen aus (siehe Kapitel 15).

### 13.2 Nachrichtenformat
Topic: `gateways/{gateway_id}/telemetry`, wobei `gateway_id` die UUID aus der REST-API ist, nicht die Seriennummer. Alle Felder sind Pflicht:

| Feld | Typ | Gültiger Bereich |
| :--- | :--- | :--- |
| `timestamp` | ISO-8601-Zeitstempel | Höchstens 5 Minuten in der Zukunft; ohne Zeitzone gilt UTC |
| `flow_temp_c` | Zahl | -20 bis 150 |
| `return_temp_c` | Zahl | -20 bis 150 |
| `outdoor_temp_c` | Zahl | -60 bis 70 |
| `pressure_bar` | Zahl | 0 bis 20 |
| `energy_kwh` | Zahl | ab 0 |
| `is_active` | Boolean | `true` oder `false` |

`NaN` und `Infinity` werden abgelehnt.

### 13.3 Verhalten bei besonderen Nachrichten

| Fall | Verhalten | Log-Stufe |
| :--- | :--- | :--- |
| Ungültiges JSON oder Werte außerhalb des Bereichs | Verworfen | `WARNING` |
| Unbekanntes Gateway oder ungültige Gateway-ID | Verworfen | `WARNING` |
| Gleicher Zeitstempel für dieselbe Anlage | Der erste Wert bleibt erhalten, das Duplikat wird ignoriert | `INFO` |
| Älterer Zeitstempel (unsortiert) | Gespeichert, `last_seen_at` bleibt unverändert | – |

Jede gültige Nachricht setzt das Gateway auf `online`. Bleiben Nachrichten aus, setzt die Gateway-Überwachung es auf `offline` (siehe Kapitel 15.3).

### 13.4 Speicherung
`telemetry` ist eine Hypertable, die TimescaleDB nach `timestamp` in Chunks von 7 Tagen aufteilt. Der Primärschlüssel `(heating_system_id, timestamp)` sorgt zusammen mit `ON CONFLICT DO NOTHING` für die Idempotenz.

Daraus folgt: Pro Anlage und Zeitstempel gibt es genau einen Messwert. Senden zwei Gateways derselben Anlage mit exakt gleichem Zeitstempel, wird nur der erste Wert gespeichert.

### 13.5 Bekannte Grenzen
- **Datenverlust bei Ausfällen:** Nachrichten, die während eines Stillstands der API oder eines Datenbankausfalls eintreffen, werden nicht nachgeholt. QoS 1 sichert nur die Übertragung zum Backend, nicht die Speicherung.
- **Keine Gateway-Authentifizierung:** Der lokale Broker erlaubt anonymen Zugriff. Jeder Client mit Zugang zum Broker kann Messwerte für ein beliebiges Gateway senden.
- **Keine Aufbewahrungsfrist:** Messwerte werden unbegrenzt gespeichert.

### 13.6 Manuell testen
Voraussetzung ist ein über die REST-API angelegtes Gateway, dessen `id` hier eingesetzt wird:

```bash
GATEWAY_ID="<id des Gateways>"
docker compose exec -T mosquitto mosquitto_pub -q 1 -t "gateways/$GATEWAY_ID/telemetry" \
  -m '{"timestamp":"2026-12-30T15:00:00Z","flow_temp_c":54.2,"return_temp_c":41.8,"outdoor_temp_c":3.5,"pressure_bar":1.6,"energy_kwh":2.4,"is_active":true}'

docker compose exec -T timescaledb psql -U thermopilot -d thermopilot \
  -c "SELECT * FROM telemetry ORDER BY timestamp DESC LIMIT 5"
```

---

## 14. Betriebsanalysen und CO₂-/Effizienzberichte

Beide Endpunkte erwarten die Parameter `from` und `to` als ISO-8601-Zeitstempel:

- `from` ist eingeschlossen, `to` ausgeschlossen. Aneinandergrenzende Zeiträume zählen dadurch keinen Messwert doppelt.
- Angaben ohne Zeitzone gelten als UTC. Bei einem Offset wie `+01:00` muss das `+` in der URL als `%2B` kodiert werden.
- Liegt `from` nicht vor `to`, antwortet die API mit `422`, bei unbekannter Anlage mit `404`.

### 14.1 Zeitgruppierte Telemetrie

```bash
curl -H "X-API-Key: dev-api-key" \
  "http://localhost:8000/api/v1/heating-systems/<id>/telemetry?from=2026-12-29T00:00:00Z&to=2026-12-30T00:00:00Z&interval=1h"
```

| `interval` | Ergebnis |
| :--- | :--- |
| `raw` | Jeder Messwert einzeln |
| `5m`, `1h` (Standard), `1d` | Zusammenfassung je Intervall mit `time_bucket` |

Jeder Eintrag in `points` enthält:

| Feld | Bedeutung |
| :--- | :--- |
| `bucket` | Beginn des Intervalls, bei `raw` der Messzeitpunkt |
| `avg_flow_temp_c`, `avg_return_temp_c`, `avg_outdoor_temp_c`, `avg_pressure_bar` | Mittelwerte |
| `total_energy_kwh` | Summe des Energieverbrauchs |
| `active_ratio` | Anteil der Messwerte mit aktivem Wärmeerzeuger (0 bis 1) |
| `sample_count` | Anzahl der Messwerte |

Intervalle ohne Messwerte fehlen in der Antwort. Tagesintervalle beginnen um 00:00 Uhr UTC, nicht um Mitternacht deutscher Zeit.

### 14.2 Effizienzbericht

```bash
curl -H "X-API-Key: dev-api-key" \
  "http://localhost:8000/api/v1/heating-systems/<id>/efficiency?from=2026-12-29T00:00:00Z&to=2026-12-30T00:00:00Z"
```

| Kennzahl | Berechnung |
| :--- | :--- |
| `avg_delta_t_c` | Mittelwert von `flow_temp_c - return_temp_c`; `null` ohne Messwerte |
| `runtime_hours` | Summe der Zeiten, in denen der Wärmeerzeuger aktiv war |
| `total_energy_kwh` | Summe von `energy_kwh` |
| `estimated_co2_kg` | `total_energy_kwh` × Emissionsfaktor des Anlagentyps |

**Laufzeit:** Der Status eines Messwerts gilt bis zum nächsten Messwert. Liegen mehr als 15 Minuten dazwischen, gilt das als Datenausfall und zählt nicht zur Laufzeit. Bei Ausfällen ist der Wert daher eher zu niedrig als zu hoch.

**Energie:** Die Summe ist nur korrekt, wenn Gateways in `energy_kwh` den Verbrauch seit der letzten Messung senden, nicht einen fortlaufenden Zählerstand.

### 14.3 Emissionsfaktoren

| Anlagentyp | kg CO₂ pro kWh |
| :--- | :--- |
| `gas` | 0,201 |
| `district_heating` | 0,150 |
| `heat_pump` | 0,120 |
| `hybrid` | 0,160 |

Die Werte sind in `app/services/analytics.py` hinterlegt. Es sind vereinfachte Annahmen ohne Quellennachweis, die vor einer fachlichen Verwendung (z. B. ESG-Berichte) durch belegte Faktoren ersetzt werden müssen.

Besonders zu prüfen ist `heat_pump`: `energy_kwh` ist die aufgenommene Energie, bei Wärmepumpen also Strom. Der Faktor 0,120 passt eher zur erzeugten Wärme und unterschätzt die Emissionen vermutlich deutlich. Das betrifft anteilig auch `hybrid`.

### 14.4 Bekannte Grenzen
- **Keine Begrenzung des Zeitraums:** Lange Zeiträume mit `interval=raw` können sehr große Antworten erzeugen, da es keine Paginierung gibt.
- **Berechnung bei jeder Anfrage:** Ergebnisse werden nicht vorberechnet. Bei großen Datenmengen wären Continuous Aggregates der nächste Schritt.

---

## 15. Störungserkennung und Alarme

### 15.1 Regeln

| `rule_code` | Schweregrad | Löst aus | Löst sich auf |
| :--- | :--- | :--- | :--- |
| `low_pressure` | `critical` | Druck unter 1,0 bar | Druck ab 1,1 bar |
| `flow_temp_below_target` | `warning` | Vorlauf mindestens 15 Minuten ununterbrochen mehr als 5 K unter Sollwert, bei aktivem Wärmeerzeuger | Vorlauf bei aktivem Wärmeerzeuger höchstens 5 K unter Sollwert, oder Sollwert entfernt |
| `gateway_timeout` | `warning` | Keine Telemetrie seit `GATEWAY_TIMEOUT_MINUTES` | Gateway sendet wieder |

Der Abstand zwischen 1,0 und 1,1 bar verhindert, dass ein Druck am Grenzwert ständig neue Alarme erzeugt. Die 15 Minuten verhindern Fehlalarme beim Aufheizen. Diese Werte sind Projektannahmen und stehen in `app/services/alert_rules.py`. Nach einer per Befehl bestätigten Sollwertänderung beginnen die 15 Minuten von vorn. Anlagen ohne `target_flow_temp_c` werden auf die Vorlauftemperatur nicht geprüft.

### 15.2 Lebenszyklus

```text
active ──(Bestätigung)──► acknowledged
   │                           │
   └──────(Normalisierung)─────┴──► resolved
```

- **Deduplizierung:** Pro Anlage und Regel, beim Timeout zusätzlich pro Gateway, gibt es höchstens einen offenen Alarm. Das sichert der eindeutige Index `uq_alerts_open` auch bei gleichzeitiger Verarbeitung. Bestätigte Alarme gelten weiter als offen.
- **Erneute Störung:** Nach dem Auflösen entsteht ein neuer Alarm, der alte bleibt als Historie erhalten.
- **Nicht ausgewertet werden** Duplikate, ältere nachgelieferte Messwerte und Messwerte archivierter Anlagen.

### 15.3 Gateway-Überwachung
`GatewayMonitor` läuft als Hintergrundaufgabe der API. Er setzt stumme Gateways auf `offline`, öffnet Alarme und löst sie wieder auf.

- Geprüft wird erst, wenn die API mindestens einen Timeout lang mit dem Broker verbunden war. So meldet ein Neustart oder Broker-Ausfall nicht alle Gateways als gestört.
- Gateways, die noch nie gesendet haben, lösen keinen Alarm aus.
- Ein Datenbankfehler wird protokolliert, die Überwachung läuft weiter.

### 15.4 Endpunkte

```bash
curl -H "X-API-Key: dev-api-key" "http://localhost:8000/api/v1/alerts?status=active&severity=critical"
curl -X POST -H "X-API-Key: dev-api-key" "http://localhost:8000/api/v1/alerts/<id>/acknowledge"
```

Filter sind `heating_system_id`, `status` und `severity`. Wiederholtes Bestätigen liefert `200` und behält den ersten Zeitpunkt. Aufgelöste Alarme ergeben `409`, unbekannte `404`.

### 15.5 Bekannte Grenzen
- **Nachtabsenkung:** Die Vorlauf-Regel kennt das Absenkfenster nicht. Eine Absenkung um mehr als 5 K kann nachts den Alarm `flow_temp_below_target` auslösen.
- **Sollwertänderung per `PATCH`:** Die Karenzzeit beginnt nur bei Änderungen per Befehl neu.
- **Keine Benachrichtigung:** Alarme sind nur über die API und im Log sichtbar.
- **Messzeit statt Empfangszeit:** `last_seen_at` enthält den Zeitstempel des Gateways. Geht dessen Uhr um mehr als den Timeout nach, gilt es trotz Telemetrie als ausgefallen.
- **Archivierte Anlagen:** Bereits offene Druck- und Vorlaufalarme bleiben nach der Archivierung offen.
- **Fehler bei der Auswertung:** Schlägt sie nach dem Speichern fehl, wird sie nicht wiederholt. Erst der nächste Messwert wird wieder geprüft.

---

## 16. Fernoptimierung und Audit-Log

### 16.1 Befehl senden

```bash
curl -X POST -H "X-API-Key: dev-api-key" -H "Content-Type: application/json" \
  "http://localhost:8000/api/v1/heating-systems/<id>/commands" \
  -d '{"command_type":"set_flow_temperature","parameters":{"target_flow_temp_c":50},"issued_by":"betreiber"}'
```

| `command_type` | `parameters` |
| :--- | :--- |
| `set_flow_temperature` | `target_flow_temp_c` (20 bis 120) |
| `set_night_setback` | `enabled`; zum Aktivieren zusätzlich `start_time`, `end_time` (`HH:MM`, Ortszeit der Anlage) und `reduction_k` (über 0 bis 30) |

`issued_by` ist Pflicht und nennt die Person oder Regel, die den Befehl auslöst. `gateway_id` ist nur nötig, wenn die Anlage mehrere Gateways hat.

| Antwort | Bedeutung |
| :--- | :--- |
| `201` | Befehl gespeichert; der Stand der Zustellung steht in `status` |
| `404` | Anlage unbekannt, oder das Gateway gehört nicht zur Anlage |
| `409` | Anlage archiviert, ohne Gateway oder Gateway nicht eindeutig |
| `422` | Ungültige Parameter |
| `503` | Broker nicht erreichbar; der Befehl ist als `failed` protokolliert und wird nicht nachgesendet |

### 16.2 Nachrichten

An `gateways/{gateway_id}/commands` (QoS 1):

```json
{"command_id": "<uuid>", "command_type": "set_flow_temperature", "parameters": {"target_flow_temp_c": 50.0}, "issued_at": "2026-12-30T16:30:00Z"}
```

Antwort des Gateways auf `gateways/{gateway_id}/commands/ack`, mit `status` gleich `acknowledged` oder `failed`:

```json
{"command_id": "<uuid>", "status": "failed", "error_message": "Ventil blockiert"}
```

MQTT kann Nachrichten mit QoS 1 mehrfach zustellen. Gateways müssen wiederholte Befehle deshalb an `command_id` erkennen.

### 16.3 Statusverlauf

```text
pending ──(Broker bestätigt)──► sent ──(Gateway-Antwort)──► acknowledged / failed
   └──(Broker nicht erreichbar)──► failed
```

- `sent` heißt, dass der Broker den Befehl angenommen hat, nicht, dass er beim Gateway angekommen ist.
- Bestätigt der Broker nicht innerhalb von 5 Sekunden, bleibt der Befehl `pending`. Eine spätere Antwort des Gateways wird trotzdem übernommen.
- Nur die erste Antwort zählt, und nur vom Gateway, an das der Befehl ging. `acknowledged_at` ist der Zeitpunkt der Antwort, auch bei `failed`.
- Ein bestätigter `set_flow_temperature` wird als `target_flow_temp_c` der Anlage übernommen. Eine verspätete Antwort überschreibt keinen neueren Sollwert.

### 16.4 Audit-Log
Jeder Befehl wird vor dem Senden in `commands` gespeichert, mit Auslöser, Parametern, Status und Zeitpunkten. `GET /api/v1/commands` listet sie, neueste zuerst. Filter sind `heating_system_id`, `gateway_id`, `status` und `command_type`.

### 16.5 Bekannte Grenzen
- **Kein Antwort-Timeout:** Antwortet ein Gateway nie, bleibt der Befehl `sent`. Es gibt keine automatische Wiederholung.
- **Offline-Gateways:** Der Versand ist erlaubt. Ob der Befehl später ankommt, hängt davon ab, ob das Gateway eine dauerhafte MQTT-Session nutzt.
- **Direkte Änderungen:** Ein per `PATCH` geänderter Sollwert wird weder an das Gateway gesendet noch protokolliert.
- **`issued_by` ist ungeprüft:** Alle Aufrufer nutzen denselben API-Key, der Wert ist eine Selbstauskunft.
- **Keine Gateway-Authentifizierung:** Jeder Client mit Zugang zum lokalen Broker kann Befehle senden oder bestätigen.

---

## 17. Client-Container

Der Client bildet die Anlagenseite ab. Er enthält Gebäude, Heizungsanlagen und Gateways als Ordner und verbindet sie mit dem Backend.

### 17.1 Ordnerstruktur

```text
client/
├── entities.example/          Versionierte Vorlage
└── entities/                  Laufzeitdaten (nicht versioniert, im Container unter /srv/entities)
    ├── buildings/rathaus/
    │   ├── entity.json        Einstellungen und Status
    │   └── .env               Schlüssel
    ├── heating_systems/gaskessel/ …
    └── gateways/gateway-gaskessel/ …
```

Enthält `client/entities/` beim Start keinen der drei Unterordner, wird die Vorlage kopiert. Einzeln gelöschte Beispiele kehren daher nicht zurück. Weitere Entitäten entstehen über die Weboberfläche (Kapitel 19), die sie sofort registriert, oder durch neue Ordner, die der Client beim nächsten Start registriert.

**`entity.json`** enthält zwei Bereiche:
- `settings`: Einstellungen. Zuordnungen verweisen auf Ordnernamen (`building`, `heating_system`).
- `status`: vom Client gepflegt, mit `backend_id`, `last_sync_at` und `last_error`, bei Gateways zusätzlich `processed_commands`.

**`.env`** enthält zwei Schlüssel. Änderungen gelten ab der nächsten Anfrage, ohne Neustart:

| Variable | Richtung | Bedeutung |
| :--- | :--- | :--- |
| `BACKEND_API_KEY` | Ausgehend | Wird als `X-API-Key` an das Backend gesendet; muss dessen `API_KEY` entsprechen |
| `CLIENT_API_KEY` | Eingehend | Muss vom Aufrufer als `X-API-Key` gesendet werden; fehlt er, ist die Entität gesperrt |

### 17.2 Ausgehende Anfragen
Beim Start registriert der Client alle Entitäten am Backend, in der Reihenfolge Gebäude, Anlagen, Gateways. Die vergebene ID steht danach als `backend_id` im Status. Bekannte Entitäten werden nur geprüft. Fehlt eine ID im Backend, wird die Entität neu angelegt. Fehler stehen in `last_error`, der Client versucht es alle 15 Sekunden erneut.

### 17.3 Eingehende Anfragen

```text
HTTP  (Port 8001)                 ──► router.py ──┐
MQTT  gateways/{id}/commands      ──► main.py   ──┴─► Gateway ──► zugehörige Heizungsanlage
```

| Endpunkt | Zweck |
| :--- | :--- |
| `GET /api/v1/{buildings,heating-systems,gateways}/{id}` | Einstellungen und Status |
| `PATCH /api/v1/{buildings,heating-systems,gateways}/{id}/settings` | Einstellungen ändern |
| `POST /api/v1/gateways/{id}/commands` | Befehl ausführen (Format siehe Kapitel 16.2), die Antwort ist die Bestätigung |
| `/api/ui/...` | Verwaltung für die Weboberfläche (siehe Kapitel 19.2) |
| `GET /health` | Liveness, ohne Schlüssel |

`{id}` ist der Ordnername oder die `backend_id`.

```bash
curl -H "X-API-Key: dev-client-gaskessel" http://localhost:8001/api/v1/heating-systems/gaskessel
```

Das Backend sendet Befehle über MQTT (FR-5.1). Der Client führt sie aus, speichert sie in der `entity.json` der Anlage und antwortet auf `commands/ack`. Wiederholt zugestellte Befehle werden an `command_id` erkannt und nicht erneut ausgeführt.

### 17.4 Bekannte Grenzen
- **Keine eigene Telemetrie:** Messwerte sendet nur der Simulator (siehe Kapitel 18). Ohne ihn werden die Gateways `offline`.
- **HTTP nur vorbereitet:** Das Backend ruft die HTTP-Endpunkte des Clients derzeit nicht selbst auf.
- **Ein Backend-Schlüssel:** Das Backend kennt nur einen gemeinsamen `API_KEY`. Eigene Schlüssel je Entität sind auf Client-Seite möglich, im Backend aber noch nicht.
- **Keine Übertragung von Einstellungen:** Änderungen per `PATCH` auf `/settings` oder in der Datei gehen nach der Registrierung nicht an das Backend. Die Weboberfläche überträgt ihre Änderungen (Kapitel 19.4).
- **Gelöschte Laufzeitdaten:** Ohne `client/entities/` registriert sich der Client neu. Gebäude und Anlagen entstehen dann doppelt, Gateways werden wegen ihrer Seriennummer mit `409` abgelehnt.
- **Linux:** Der Container schreibt mit der Benutzer-ID 1000, `client/entities/` muss für sie beschreibbar sein.

---

## 18. Gateway-Simulator

`python -m client.simulator` läuft als Service `simulator`. Er sendet alle 5 Sekunden Telemetrie für jedes registrierte Gateway des Clients. Weitere Anlagen entstehen wie in Kapitel 17.1 beschrieben durch neue Ordner.

### 18.1 Zusammenspiel

```text
Backend ──(Befehl)──► client ──(Bestätigung)──► Backend
                        │ speichert Sollwert
                        ▼
                   entity.json ──► simulator ──(Telemetrie)──► Backend
```

Befehle bestätigt der Client. Der Simulator liest die `entity.json` vor jeder Messung (nur lesend), ein neuer Sollwert wirkt daher ab der nächsten Messung auf den Vorlauf.

### 18.2 Anlagenmodell

| Größe | Verhalten |
| :--- | :--- |
| Vorlauf | Pendelt um den Sollwert: Brenner an bei 3 K darunter, aus bei 3 K darüber. Die Nachtabsenkung senkt den Sollwert im Zeitfenster |
| Rücklauf | Bei aktivem Brenner 15 K unter Vorlauf, bei Wärmepumpen 6 K |
| Außentemperatur | Winterlicher Tagesgang zwischen -1 und 7 °C |
| Energie | 60 % der Nennleistung bei aktivem Brenner, bei Wärmepumpen der aufgenommene Strom. Nicht zugestellter Verbrauch zählt zur nächsten Messung |
| Druck | 1,6 bar |

Das Modell ist stark vereinfacht und nur für Demo und Tests gedacht.

**Störung:** Im Mittel alle 5 Minuten je Anlage fällt der Druck für 2 Minuten auf 0,7 bar. Der Alarm `low_pressure` öffnet sich und löst sich danach auf. Für eine kürzere Wartezeit: `SIMULATOR_FAULT_INTERVAL_SECONDS=60 docker compose up -d`.

### 18.3 Demo

```bash
docker compose up -d --build --wait

# Alarme ansehen (der erste erscheint nach etwa 3 bis 8 Minuten)
curl -H "X-API-Key: dev-api-key" "http://localhost:8000/api/v1/alerts"

# Anlagen-ID ermitteln und Sollwert ändern
curl -H "X-API-Key: dev-api-key" "http://localhost:8000/api/v1/heating-systems"
curl -X POST -H "X-API-Key: dev-api-key" -H "Content-Type: application/json" \
  "http://localhost:8000/api/v1/heating-systems/<id>/commands" \
  -d '{"command_type":"set_flow_temperature","parameters":{"target_flow_temp_c":70},"issued_by":"demo"}'
```

### 18.4 Bekannte Grenzen
- **Datenmenge:** Je Gateway entstehen rund 17.000 Messwerte pro Tag, eine Aufbewahrungsfrist gibt es nicht.
- **Nur Druckabfälle:** Andere Störungen werden nicht simuliert. Ein Gateway-Ausfall lässt sich mit `docker compose stop simulator` auslösen.
- **Neustart:** Der Simulator beginnt dann wieder nahe am Sollwert und ohne laufende Störung.

---

## 19. Weboberfläche des Clients

Unter <http://localhost:8001> lassen sich Gebäude, Heizungsanlagen und Gateways anlegen, ansehen, ändern und löschen. Die Oberfläche nutzt React und Tailwind CSS. Jede Änderung geht an das Backend und steht danach in den Dateien unter `client/entities/`. Eine eigene Datenbank hat der Client nicht.

Das horizontale Menü hat zwei Punkte: `GET /api/v1/meta` zeigt die Metadaten des Backends und ist nach der Anmeldung geöffnet, „Entitäten“ enthält die Verwaltung.

### 19.1 Aufbau

```text
Browser (React) ──/api/ui, X-UI-Key──► ui_api.py ──┬─► Backend /api/v1
                                                    └─► store.py ──► client/entities/
```

| Pfad | Aufgabe |
| :--- | :--- |
| `client/ui/src/` | Oberfläche; die Formularfelder je Art stehen in `model.ts` |
| `client/ui_api.py` | Endpunkte, Prüfungen und deutsche Fehlermeldungen |
| `client/store.py` | Ordner anlegen, `entity.json` schreiben, Ordner löschen |

`client/Dockerfile` baut die Oberfläche in einer Node-Stufe. Das fertige Image enthält nur die statischen Dateien, FastAPI liefert sie auf demselben Port aus.

### 19.2 Endpunkte

`{art}` ist `buildings`, `heating-systems` oder `gateways`, `{name}` der Ordnername.

| Endpunkt | Anfrage an das Backend | Wirkung im Ordner |
| :--- | :--- | :--- |
| `GET /api/ui/{art}` | – | Liest alle `entity.json` |
| `POST /api/ui/{art}` | `POST /api/v1/{art}` | Legt einen Ordner mit `entity.json` und `.env` an |
| `PATCH /api/ui/{art}/{name}` | `PATCH /api/v1/{art}/{id}` | Ändert `settings` in der `entity.json` |
| `DELETE /api/ui/{art}/{name}` | `POST /api/v1/{art}/{id}/archive` | Löscht den Ordner samt Schlüsseln |
| `GET /api/ui/backend/meta` | `GET /api/v1/meta` | – |

- **Anmeldung:** Alle Endpunkte verlangen `UI_API_KEY` im Header `X-UI-Key`. Der Browser merkt sich den Schlüssel nur für den geöffneten Tab. Schlüssel der Entitäten gibt die API nie aus.
- **Ordnername:** Er entsteht aus Name oder Seriennummer (`Schule Süd` → `schule-sued`) und bleibt bei Umbenennungen gleich. Ist er vergeben, wird eine Nummer angehängt.
- **Schlüssel neuer Entitäten:** `CLIENT_API_KEY` wird zufällig erzeugt, `BACKEND_API_KEY` stammt aus `NEW_ENTITY_BACKEND_API_KEY`. Docker Compose setzt dafür den Wert von `API_KEY` ein.

### 19.3 Regeln

| Fall | Antwort |
| :--- | :--- |
| Ungültige Eingabe oder unbekannte Zuordnung | `422`, das Feld wird markiert |
| Seriennummer lokal oder im Backend bereits vergeben | `409` |
| Übergeordneter Eintrag noch nicht am Backend registriert | `409` |
| Backend nicht erreichbar oder Fehlerantwort | `502`, die Dateien bleiben unverändert |
| Löschen, obwohl noch Anlagen oder Gateways zugeordnet sind | `409` mit deren Namen |
| Zuordnung oder Seriennummer nach der Registrierung ändern | `409`, das Feld ist gesperrt |

### 19.4 Verhältnis zum Backend

Der Client sendet jede Änderung zuerst an das Backend und schreibt erst nach dessen Zusage die Dateien. Die API-Schlüssel des Backends gelangen nicht in den Browser. Neue Einträge nutzen `NEW_ENTITY_BACKEND_API_KEY`, bestehende den `BACKEND_API_KEY` aus ihrer `.env`.

- **Anlegen:** Der Eintrag ist sofort registriert. Ordnernamen in `building` und `heating_system` werden durch die Backend-IDs ersetzt.
- **Ändern:** Nur geänderte Werte werden übertragen. Die Nachtabsenkung kennt das Backend nicht als Stammdatum, sie bleibt lokal. Einträge mit dem Status „Nur lokal“ werden nur in der Datei geändert und beim nächsten Start registriert.
- **Löschen:** Das Backend archiviert den Eintrag, Messwerte und Befehle bleiben erhalten. Danach wird der Ordner gelöscht.
- **Lesen:** Die Listen kommen aus den Dateien. Änderungen, die direkt am Backend erfolgen, erscheinen hier nicht.

### 19.5 Entwicklung

Benötigt wird Node.js 24. Der Entwicklungsserver leitet `/api` an den laufenden Client auf Port 8001 weiter:

```bash
cd client/ui
npm ci
npm run dev
npm run build   # Typprüfung und Build
```

`client/ui/.npmrc` legt die öffentliche npm-Registry fest, damit eine abweichende persönliche Konfiguration den Build nicht beeinflusst.

### 19.6 Bekannte Grenzen
- **Keine gemeinsame Transaktion:** Bricht der Client zwischen der Antwort des Backends und dem Schreiben der Datei ab, weichen beide voneinander ab.
- **Ein Schlüssel für alle:** Es gibt keine Benutzer, keine Rollen und kein Änderungsprotokoll.
- **Keine Oberflächentests:** Automatisiert getestet ist die API (`TC-053` bis `TC-063`), die React-Komponenten nicht.
- **Keine Live-Aktualisierung:** Änderungen durch Befehle erscheinen erst nach „Aktualisieren“.

---

## 20. Weboberfläche des Backends

Unter <http://localhost:8000> zeigt das Backend die Messwerte, die es über MQTT empfangen und gespeichert hat. Die Oberfläche nutzt React, Bootstrap und Recharts. Das Menü enthält „Messwerte“, „Gebäude“, „Heizungssysteme“, „Gateways“, „Alarme“ und „Observability“. Die einzige Änderung, die sie vornimmt, ist das Bestätigen von Alarmen. Die Anmeldung erfolgt mit dem `API_KEY`, den der Browser nur für den geöffneten Tab speichert.

### 20.1 Aufbau

```text
Gateway ──MQTT──► Backend ──► TimescaleDB
                     ▲
Browser (React) ─────┘  /api/v1, X-API-Key
```

`app/ui/src/` enthält die Oberfläche. Das `Dockerfile` baut sie in einer Node-Stufe, FastAPI liefert die Dateien unter `/ui/` aus und leitet `/` dorthin weiter. Ohne Build (z. B. bei einem lokalen Start mit `uv`) fehlen nur diese beiden Adressen.

### 20.2 Anzeige

| Bereich | Inhalt | Quelle |
| :--- | :--- | :--- |
| Gateway | Status und letzter Kontakt | `GET /gateways` |
| Aktuelle Messwerte | Vorlauf, Sollwert, Rücklauf, Außen, Druck, Brenner/Verdichter | `GET /heating-systems/{id}/telemetry`, Sollwert aus `GET /heating-systems` |
| Auswertung | Energie, CO₂, Laufzeit, Spreizung, Anzahl der Messwerte | `GET /heating-systems/{id}/efficiency` |
| Diagramme | Temperaturen, Druck mit Alarmgrenze, Energieverbrauch | `GET /heating-systems/{id}/telemetry` |
| Alarme | Tabelle mit Status, Schweregrad, Regel, Meldung, Zeitstempeln und Bestätigung | `GET /alerts`, `POST /alerts/{id}/acknowledge` |
| Gebäude | Liste der aktiven Gebäude | `GET /buildings` |
| Gebäude, Klick auf eine Zeile | Gebäudedaten und aktive Heizungsanlagen | `GET /buildings/{id}`, `GET /heating-systems?building_id={id}` |
| Heizungssysteme | Liste der aktiven Anlagen | `GET /heating-systems` |
| Heizungssysteme, Klick auf eine Zeile | Eigenschaften der Anlage | `GET /heating-systems/{id}` |
| Gateways | Liste der aktiven Gateways, alle 10 Sekunden neu | `GET /gateways` |
| Gateways, Klick auf eine Zeile | Eigenschaften des Gateways, alle 10 Sekunden neu | `GET /gateways/{id}` |
| Observability | Antworten und HTTP-Status der Statusprüfungen | `GET /health`, `GET /ready` (ohne `/api/v1`) |

| Zeitraum | Linien | Energiebalken | Aktualisierung |
| :--- | :--- | :--- | :--- |
| 15 Minuten, 1 Stunde | Einzelne Messwerte | 5 Minuten | 10 Sekunden |
| 24 Stunden | Mittelwerte je 5 Minuten | 1 Stunde | 60 Sekunden |
| 7 Tage, 30 Tage | Mittelwerte je Stunde | 1 Tag | 60 Sekunden |

- **Beginn des Zeitraums:** Er wird auf einen vollen Energiebalken abgerundet. „1 Stunde“ umfasst deshalb bis zu 65 Minuten, „7 Tage“ bis zu 8 Tage. Tagesbalken beginnen um Mitternacht UTC.
- **Datenlücken:** Die Linien werden unterbrochen. Messwerte, die älter als 5 Minuten sind, gelten nicht als aktuell.

### 20.3 Entwicklung

Benötigt wird Node.js 24. Der Entwicklungsserver leitet `/api`, `/health` und `/ready` an das laufende Backend auf Port 8000 weiter:

```bash
cd app/ui
npm ci
npm run dev
npm run build   # Typprüfung und Build
```

### 20.4 Bekannte Grenzen
- **Gebäude und Heizungssysteme ohne automatische Aktualisierung:** Die Listen werden beim Öffnen des Menüpunkts geladen, die Details beim Aufklappen.
- **Mittelwerte glätten:** Ab 24 Stunden sind kurze Druckabfälle abgeschwächt oder nicht sichtbar.
- **Voller API-Zugriff:** Der `API_KEY` erlaubt auch Änderungen und Befehle, nicht nur das Lesen.
- **Alarmgrenze doppelt gepflegt:** Der Wert 1,0 bar steht in `Charts.tsx` und in `app/services/alert_rules.py`.
- **Keine Oberflächentests:** Automatisiert getestet ist nur die Auslieferung (`TC-065`).
