# ThermoPilot: Umsetzungsschritte

Die Umsetzung der funktionalen Anforderungen (siehe `Funktionale_Anforderungen.md`) ist in 9 aufeinander aufbauende Schritte unterteilt. Jeder Schritt entspricht einem GitHub-Issue.

---

## `fapi-2`: Projekt-Grundgerüst, Docker-Compose & Observability

**Umfang:**
- Python/FastAPI-Projektstruktur anlegen (saubere Trennung in API-, Service- und Repository-Layer, `pyproject.toml`, `.env.example`, `.gitignore`)
- `Dockerfile` und `docker-compose.yml` mit **FastAPI**, **TimescaleDB** und **Eclipse Mosquitto** (MQTT-Broker)
- Strukturiertes JSON-Logging einrichten
- Endpunkte `/health` und `/ready` (inkl. Erreichbarkeitsprüfung für DB und MQTT)

**Akzeptanzkriterien:** `docker compose up` startet alle Services fehlerfrei; `/health` und `/ready` liefern `200 OK`.

---

## `fapi-3`: Datenbankschema, Alembic-Migrationen & API-Basis

**Umfang:**
- SQLAlchemy-/SQLModel-Modelle für Gebäude, Heizungsanlagen, Gateways, Alarme und Befehle
- Alembic einrichten und initiale Migration inkl. relationaler Indizes erstellen
- Versioniertes API-Routing unter `/api/v1/...` und OpenAPI-Metadaten konfigurieren
- Authentifizierungs-Grundlage (API-Key oder JWT) für geschützte Endpunkte

**Akzeptanzkriterien:** Migrationen laufen sauber auf einer frischen TimescaleDB-Instanz durch; OpenAPI-Doku unter `/docs` ist erreichbar.

---

## `fapi-4`: Anlagen- und Gateway-Verwaltung (FR-1.1 – FR-1.3)

**Umfang:**
- CRUD-Endpunkte für Gebäude und Heizungsanlagen (Anlagentyp `gas`, `heat_pump`, `district_heating`, `hybrid`, Nennleistung, Standort, Archivierung)
- Gateway-Provisionierung: Zuordnung zu Heizungsanlagen, Status (`online`/`offline`), Firmware-Version, `last_seen_at`
- Paginierung und Filterung (z. B. nach Gebäude, Anlagentyp, Status)
- Unit- und Integrationstests mit `pytest`

**Akzeptanzkriterien:** Alle CRUD-, Filter- und Paginierungsfälle sind per API nutzbar und durch Tests abgedeckt.

---

## `fapi-5`: MQTT-Telemetrieaufnahme & TimescaleDB-Hypertable (FR-2.1 – FR-2.3)

**Umfang:**
- Alembic-Migration für die Telemetrie-Hypertable inkl. Index `(heating_system_id, timestamp DESC)`
- MQTT-Consumer mit Subscription auf `gateways/{gateway_id}/telemetry`
- Pydantic-Validierung für `flow_temp_c`, `return_temp_c`, `outdoor_temp_c`, `pressure_bar`, `energy_kwh`, `is_active`
- Fehlerhafte Payloads protokollieren/verwerfen ohne Absturz; Idempotenz bei doppelten oder leicht unsortierten Zeitstempeln; `last_seen_at` am Gateway aktualisieren

**Akzeptanzkriterien:** Gültige MQTT-Nachrichten landen in TimescaleDB; ungültige oder doppelte Nachrichten werden stabil abgefangen.

---

## `fapi-6`: Betriebsanalysen & CO₂-/Effizienzberichte (FR-3.1 – FR-3.2)

**Umfang:**
- REST-Endpunkt für zeitgruppierte Telemetrie (`from`, `to`, `interval` wie `5m`, `1h`, `1d`) via TimescaleDB `time_bucket` / Continuous Aggregates
- REST-Endpunkt für Effizienzkennzahlen pro Anlage: mittleres ΔT (`flow_temp_c - return_temp_c`), Laufzeitstunden, Gesamtenergieverbrauch und geschätzte CO₂-Emissionen nach Anlagentyp
- Unit- und Integrationstests für Berechnungen und Zeitbereichsabfragen

**Akzeptanzkriterien:** Aggregierte Zeitreihen und KPI-Berechnungen liefern korrekte Werte für definierte Testdaten.

---

## `fapi-7`: Automatische Fehlererkennung & Alarmierung (FR-4.1 – FR-4.2)

**Umfang:**
- Regel-Engine zur Auswertung eingehender Telemetrie bzw. periodischer Prüfungen:
  - Niedriger Anlagendruck (`< 1.0 bar`)
  - Vorlauftemperatur unter Sollwert bei aktivem Brenner
  - Gateway-Heartbeat-Timeout (keine Telemetrie seit `N` Minuten)
- Alarm-Lebenszyklus: Schweregrad (`warning`, `critical`), Deduplizierung aktiver Alarme, Auto-Resolve bei Normalisierung
- REST-Endpunkte zum Auflisten und Bestätigen (`POST /api/v1/alerts/{id}/acknowledge`)
- Tests für alle Fehlerregeln und Zustandsübergänge

**Akzeptanzkriterien:** Störungen erzeugen genau einen aktiven Alarm, normalisierte Werte lösen ihn automatisch auf, und Bestätigungen werden gespeichert.

---

## `fapi-8`: Fernoptimierung / „Auto-Pilot“-Befehle (FR-5.1 – FR-5.2)

**Umfang:**
- REST-Endpunkt zum Versand von Parameteränderungen (z. B. Vorlauf-Solltemperatur, Nachtabsenkung) mit Publish auf `gateways/{gateway_id}/commands`
- MQTT-Subscription auf `gateways/{gateway_id}/commands/ack` zur Statusverfolgung (`pending` → `sent` → `acknowledged` / `failed`)
- Audit-Log aller Parameteränderungen inkl. Abfrage-Endpunkt
- Unit- und Integrationstests

**Akzeptanzkriterien:** Befehle werden per MQTT versendet, Bestätigungen aktualisieren den Status und jede Änderung ist im Audit-Log nachvollziehbar.

---

## `fapi-9`: Simuliertes IoT-Gateway (FR-6.1)

**Umfang:**
- Eigenständiges Python-Skript, das 2–3 Heizungsanlagen simuliert
- Periodisches Senden realistischer Telemetrie über MQTT
- Gelegentliche Störungsinjektion (z. B. Druckabfall) zum Testen der Alarmierung
- Empfang und Bestätigung eingehender Optimierungsbefehle auf `commands/ack`
- Einbindung als Service in `docker-compose.yml`

**Akzeptanzkriterien:** Mit `docker compose up` läuft eine vollständige End-to-End-Demo inkl. Live-Daten, Alarmen und Befehlsbestätigungen.

---

## `fapi-10`: CI-Pipeline, Qualitätssicherung & Dokumentation

**Umfang:**
- GitHub-Actions-Workflow für Linting (`ruff`), Typprüfung (`mypy`) und `pytest` (Unit- & Integrationstests)
- `README.md` mit Projektüberblick, lokalem Setup und Demo-Ablauf
- Kurze Dokumentation zentraler Architekturentscheidungen (z. B. in `docs/architecture.md`)

**Akzeptanzkriterien:** CI-Pipeline läuft auf Pull Requests grün durch; das Projekt ist anhand der `README.md` reproduzierbar startbar.
