# Technisches Handbuch: Kernkomponenten von ThermoPilot

**Dokumenttyp:** Technisches Handbuch  
**Projekt:** ThermoPilot (IoT-Heizungstelemetrie, Fehlererkennung & Fernoptimierung)  
**Ticket:** `fapi-2`  

---

## 1. Übersicht und Systemkontext

ThermoPilot verarbeitet kontinuierliche Sensordaten aus Heizungsanlagen, erkennt Störungen und sendet Optimierungsbefehle an IoT-Gateways zurück. Die zugrunde liegende Infrastruktur stützt sich auf drei zentrale Komponenten:

1. **FastAPI** – Anwendungs-Backend und REST-API-Schicht
2. **TimescaleDB** – Relationale Datenbank mit Zeitreihen-Erweiterung (PostgreSQL)
3. **Eclipse Mosquitto** – MQTT-Message-Broker für die IoT-Kommunikation

Jede Komponente erfüllt eine klar abgegrenzte Aufgabe im Gesamtsystem und wird im Rahmen von `fapi-2` als eigenständiger Container über `docker-compose.yml` betrieben.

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

| Komponente | Standard-Port | Primäres Protokoll | Aufgabe im Stack |
| :--- | :--- | :--- | :--- |
| **FastAPI** | `8000` | HTTP / REST | API, Geschäftslogik, MQTT-Client, Observability |
| **TimescaleDB** | `5432` | PostgreSQL Wire Protocol | Relationale Stammdaten & Zeitreihen-Hypertables |
| **Eclipse Mosquitto** | `1883` | MQTT (TCP) | Nachrichtenvermittlung zwischen Gateways und Backend |
