# Test-Dokumentation: ThermoPilot

**Dokumenttyp:** Test- und Nachverfolgbarkeitsdokumentation  
**Projekt:** ThermoPilot (IoT-Heizungstelemetrie, Fehlererkennung & Fernoptimierung)  
**Stand:** `fapi-2` bis `fapi-6` (28 automatisierte Tests in 10 Testdateien)

---

## 1. Teststrategie

Die Test-Suite trennt gezielt zwischen **Unit-Tests** und **Integrationstests**:

- **Unit-Tests:** Arbeiten ohne laufende Datenbank und ohne MQTT-Broker. Durch `Protocol`-Schnittstellen in `app/services/` und FastAPI-`dependency_overrides` werden Repositories und Clients durch leichtgewichtige In-Memory-Attrappen ersetzt. Sie laufen in wenigen Millisekunden und prüfen Geschäftslogik, Validierung, Fehlercodes und Sonderfälle.
- **Integrationstests (`tests/test_*_integration.py`):** Laufen gegen die echte **TimescaleDB**-Instanz (über `docker compose up`) und prüfen das Zusammenspiel aus SQLAlchemy-Modellen, Alembic-Schema, PostgreSQL-Constraints, `ON CONFLICT DO NOTHING` und TimescaleDB-Hypertables. Ist die Datenbank lokal nicht erreichbar, werden diese Tests automatisch übersprungen (`pytest.skip`).

**Ausführung:**
```bash
uv run pytest -v
```

---

## 2. Anforderungs-Zuordnung (Traceability-Matrix)

| Anforderung | Beschreibung | Testdatei | Testart |
| :--- | :--- | :--- | :--- |
| **FR-1.1** | Gebäude- und Heizungsanlagen-CRUD & Archivierung | `tests/test_assets_unit.py`, `tests/test_assets_integration.py` | Unit, Integration |
| **FR-1.2** | Gateway-Provisionierung, Status, Firmware, `last_seen_at` | `tests/test_assets_unit.py`, `tests/test_assets_integration.py` | Unit, Integration |
| **FR-1.3** | API-Versionierung `/api/v1/...`, Paginierung & Filter | `tests/test_api_v1.py`, `tests/test_assets_unit.py`, `tests/test_assets_integration.py` | Unit, Integration |
| **FR-2.1** | MQTT-Telemetrie-Subscription & Topic-Zuordnung | `tests/test_telemetry_unit.py`, `tests/test_telemetry_integration.py` | Unit, Integration |
| **FR-2.2** | Pydantic-Validierung, Fehlerrobustheit & Idempotenz | `tests/test_telemetry_unit.py`, `tests/test_telemetry_integration.py` | Unit, Integration |
| **FR-2.3** | TimescaleDB-Hypertable & Index `(heating_system_id, timestamp DESC)` | `tests/test_models.py`, `tests/test_telemetry_integration.py` | Unit, Integration |
| **FR-3.1** | Zeitgruppierte Telemetrie-Abfragen | `tests/test_analytics_unit.py`, `tests/test_analytics_integration.py` | Unit, Integration |
| **FR-3.2** | Effizienzkennzahlen & CO₂-Schätzung | `tests/test_analytics_unit.py`, `tests/test_analytics_integration.py` | Unit, Integration |
| **NFR Datenbank** | SQLAlchemy-Modelle, relationale & Zeitreihen-Indizes | `tests/test_models.py` | Unit |
| **NFR API & Sicherheit** | OpenAPI-Doku (`/docs`, `/openapi.json`), API-Key-Schutz | `tests/test_api_v1.py` | Unit |
| **NFR Observability** | `/health`, `/ready` (DB/MQTT-Checks) & JSON-Logging | `tests/test_health.py`, `tests/test_logging.py` | Unit |

---

## 3. Erläuterung der einzelnen Testdateien

### 3.1 `tests/test_health.py` (5 Tests – NFR Observability)
Prüft die Liveness- und Readiness-Endpunkte mit Fake-Implementierungen für Datenbank und MQTT:
- `test_health_is_independent_of_dependencies`: `/health` liefert `200 OK`, selbst wenn DB und MQTT ausgefallen sind.
- `test_ready_when_all_dependencies_are_available`: `/ready` liefert `200 OK` mit `status: "ready"`, wenn beide Abhängigkeiten erreichbar sind.
- `test_not_ready_when_a_dependency_is_missing` (3 parametrisierte Fälle): `/ready` liefert `503 Service Unavailable` bei Datenbankfehler, Datenbank-Timeout oder getrennter MQTT-Verbindung und weist die betroffene Komponente als `"unavailable"` aus.

### 3.2 `tests/test_logging.py` (2 Tests – NFR Observability)
Prüft den `JsonFormatter` in `app/core/logging.py`:
- `test_formats_message_and_extra_fields_as_json`: Stellt sicher, dass Log-Einträge als valides JSON inkl. UTC-Zeitstempel und benutzerdefinierter `extra`-Felder ausgegeben werden.
- `test_includes_exception_on_a_single_line`: Stellt sicher, dass Exceptions einzeilig (ohne Zeilenumbrüche im JSON-Output) im Feld `exception` serialisiert werden.

### 3.3 `tests/test_api_v1.py` (5 Tests – FR-1.3, NFR API & Sicherheit)
Prüft die versionierte API-Basis unter `/api/v1` und die Authentifizierung per `X-API-Key`:
- `test_v1_rejects_missing_api_key`, `test_v1_rejects_invalid_api_key`, `test_v1_rejects_non_ascii_api_key`: Fehlende, falsche und Nicht-ASCII-Schlüssel werden sauber mit `401 Unauthorized` abgewiesen (kein `500`-Fehler).
- `test_v1_accepts_valid_api_key`: Gültiger Schlüssel erhält `200 OK` auf `/api/v1/meta`.
- `test_openapi_docs_and_schema_are_available`: Prüft, dass `/docs` erreichbar ist und `/openapi.json` Titel, `/api/v1/meta` sowie das `APIKeyHeader`-Sicherheitsschema enthält.

### 3.4 `tests/test_models.py` (2 Tests – NFR Datenbank, FR-2.3)
Prüft die zentrale SQLAlchemy-Metadaten-Registrierung (`Base.metadata`):
- `test_all_expected_tables_are_registered`: Verifiziert, dass alle 6 Tabellen (`buildings`, `heating_systems`, `gateways`, `alerts`, `commands`, `telemetry`) registriert sind.
- `test_expected_relational_indexes_exist`: Verifiziert, dass alle erwarteten relationalen Indizes sowie der Zeitreihen-Index `ix_telemetry_heating_system_id_timestamp_desc` definiert sind.

### 3.5 `tests/test_assets_unit.py` (2 Tests – FR-1.1, FR-1.2, FR-1.3)
Prüft die komplette Geschäftslogik der Anlagen- und Gateway-Verwaltung über In-Memory-Repositories:
- `test_building_crud_archive_filter_and_pagination`: Anlegen, Aktualisieren (`PATCH`), Soft-Archivierung (`POST .../archive`), Filterung (`is_archived=false`), Paginierung (`limit`, `offset`, `total`) und `404` bei unbekannter ID.
- `test_heating_system_and_gateway_lifecycle`: `404` bei Anlage für unbekanntes Gebäude, Anlegen & Filtern von Heizungsanlagen (`building_id`, `system_type`), Gateway-Provisionierung, `409 Conflict` bei doppelter Seriennummer, Status-/Firmware-Update und Filterung nach `status=online`.

### 3.6 `tests/test_assets_integration.py` (1 Test – FR-1.1, FR-1.2, FR-1.3)
- `test_assets_crud_against_timescaledb`: Führt einen vollständigen CRUD- und Filter-Durchlauf (Gebäude → Heizungsanlage → Gateway) über den FastAPI-`TestClient` gegen die echte TimescaleDB aus und räumt das erzeugte Testgebäude im `finally`-Block per Kaskade wieder auf.

### 3.7 `tests/test_telemetry_unit.py` (3 Tests – FR-2.1, FR-2.2)
Prüft die MQTT-Telemetrieverarbeitung im `TelemetryService`:
- `test_parse_gateway_id`: Extraktion gültiger UUIDs aus `gateways/{gateway_id}/telemetry` sowie Ablehnung ungültiger Topics/UUIDs.
- `test_ingest_valid_duplicate_and_out_of_order`: Gültige Messung setzt Gateway auf `online` und aktualisiert `last_seen_at`; Duplikat mit gleichem Zeitstempel wird idempotent ignoriert; älterer (unsortierter) Zeitstempel wird gespeichert, setzt `last_seen_at` aber nicht zurück.
- `test_ingest_rejects_malformed_and_unknown_without_crashing`: Fehlerhaftes JSON, Werte außerhalb der Grenzwerte, `Infinity`, Zeitstempel in der Zukunft sowie unbekannte Gateways werden ohne Absturz verworfen.

### 3.8 `tests/test_telemetry_integration.py` (1 Test – FR-2.1, FR-2.2, FR-2.3)
- `test_telemetry_hypertable_and_idempotent_ingestion`: Prüft direkt in `timescaledb_information.hypertables`, dass `telemetry` als Hypertable angelegt ist, testet das idempotente Einfügen über `ON CONFLICT DO NOTHING` in PostgreSQL (2 identische Nachrichten → genau 1 Datensatz) und verifiziert, dass `gateway.status` auf `online` und `last_seen_at` gesetzt wurden.

### 3.9 `tests/test_analytics_unit.py` (6 Tests – FR-3.1, FR-3.2)
Prüft Endpunkte und `AnalyticsService` mit einem Fake-Repository:
- `test_telemetry_series_and_range_validation`: Antwortformat, `422` bei vertauschtem Zeitraum, Zeitangaben ohne Zeitzone als UTC und `404` bei unbekannter Anlage.
- `test_efficiency_kpis_for_each_system_type` (4 parametrisierte Fälle): Kennzahlen und CO₂-Berechnung für jeden Anlagentyp.
- `test_efficiency_handles_empty_telemetry`: Ein Zeitraum ohne Messwerte liefert `null` bzw. `0` statt eines Fehlers.

### 3.10 `tests/test_analytics_integration.py` (1 Test – FR-3.1, FR-3.2)
- `test_analytics_time_bucket_and_efficiency_against_timescaledb`: Prüft die SQL-Berechnungen mit festen Testdaten: Gruppierung mit `time_bucket` (`1h`), ΔT, Energie, CO₂ und Laufzeit. Ein Messwert genau auf der Obergrenze zählt erst zum nächsten Zeitraum, und Datenlücken zählen nicht zur Laufzeit.

---

## 4. Aktuelle Abdeckungslücken und Ausblick

- **MQTT-Broker-Strecke:** Die Integrationstests rufen `TelemetryService` direkt gegen TimescaleDB auf. Der physische Nachrichtenweg über Eclipse Mosquitto wird aktuell manuell verifiziert (siehe `docs/Technologie_Handbuch.md`, Kapitel 13.6).
- **Intervalle `raw`, `5m` und `1d`:** Automatisiert gegen die Datenbank getestet ist nur `1h`.
- **Noch offene Anforderungen (`fapi-7` bis `fapi-10`):** Tests für Fehlererkennung & Alarme (FR-4), Fernoptimierungsbefehle (FR-5) sowie den Gateway-Simulator (FR-6) werden in den jeweiligen Folgetickets ergänzt und in `fapi-10` in die CI-Pipeline eingebunden.
