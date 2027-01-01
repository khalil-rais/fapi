# Test-Dokumentation: ThermoPilot

**Dokumenttyp:** Test- und Nachverfolgbarkeitsdokumentation  
**Projekt:** ThermoPilot (IoT-Heizungstelemetrie, Fehlererkennung & Fernoptimierung)  
**Stand:** `fapi-2` bis `fapi-11`, `fapi-19` und `fapi-20` (65 Testfälle `TC-001` bis `TC-065`, 88 ausgeführte Durchläufe in 19 Testdateien)

---

## 1. Teststrategie & Test-IDs

Die Test-Suite trennt gezielt zwischen **Unit-Tests** und **Integrationstests**:

- **Unit-Tests:** Arbeiten ohne laufende Datenbank und ohne MQTT-Broker. Durch `Protocol`-Schnittstellen in `app/services/` und FastAPI-`dependency_overrides` werden Repositories und Clients durch leichtgewichtige In-Memory-Attrappen ersetzt.
- **Integrationstests (`tests/test_*_integration.py`):** Laufen gegen die echte **TimescaleDB**-Instanz (über `docker compose up`) und prüfen SQLAlchemy-Modelle, Alembic-Schema, `ON CONFLICT DO NOTHING`, Hypertables und `time_bucket`. Ist die Datenbank lokal nicht erreichbar, werden sie automatisch übersprungen (`pytest.skip`). Mit `REQUIRE_INTEGRATION=1` schlagen sie stattdessen fehl; so läuft die CI.

**Test-IDs & Ausführung:**  
Jeder Testfall trägt den Marker `@pytest.mark.test_id("TC-xxx")`. Über `tests/conftest.py` steht die ID in der Ausgabe hinter dem Ergebnis (z. B. `PASSED [TC-001]`), und in `pyproject.toml` ist `-v` als Standard hinterlegt. Ein einfaches

```bash
uv run pytest
```

liefert daher immer eine ausführliche Ausgabe mit allen `[TC-xxx]`-IDs.

---

## 2. Anforderungs-Zuordnung (Traceability-Matrix)

| Anforderung | Beschreibung | Test-IDs | Testart |
| :--- | :--- | :--- | :--- |
| **FR-1.1** | Gebäude- und Heizungsanlagen-CRUD & Archivierung | `TC-013`, `TC-014`, `TC-015` | Unit, Integration |
| **FR-1.2** | Gateway-Provisionierung, Status, Firmware, `last_seen_at`, Archivierung | `TC-014`, `TC-015`, `TC-064` | Unit, Integration |
| **FR-1.3** | API-Versionierung `/api/v1/...`, Paginierung & Filter | `TC-006`–`TC-010`, `TC-013`–`TC-015` | Unit, Integration |
| **FR-2.1** | MQTT-Telemetrie-Subscription & Topic-Zuordnung | `TC-016`, `TC-017`, `TC-019` | Unit, Integration |
| **FR-2.2** | Pydantic-Validierung, Fehlerrobustheit & Idempotenz | `TC-017`, `TC-018`, `TC-019` | Unit, Integration |
| **FR-2.3** | TimescaleDB-Hypertable & Index `(heating_system_id, timestamp DESC)` | `TC-011`, `TC-012`, `TC-019` | Unit, Integration |
| **FR-3.1** | Zeitgruppierte Telemetrie-Abfragen (`time_bucket`) | `TC-020`, `TC-023` | Unit, Integration |
| **FR-3.2** | Effizienzkennzahlen & CO₂-Schätzung | `TC-021`, `TC-022`, `TC-023` | Unit, Integration |
| **FR-4.1** | Störungsregeln (Druck, Vorlauf, Gateway-Timeout) | `TC-024`–`TC-031` | Unit, Integration |
| **FR-4.2** | Alarm-Lebenszyklus, Deduplizierung, Bestätigung | `TC-028`–`TC-032` | Integration |
| **FR-5.1** | Befehlsversand über REST und MQTT | `TC-033`–`TC-036`, `TC-040` | Unit, Integration |
| **FR-5.2** | Befehlsverfolgung, Bestätigung, Audit-Log | `TC-034`, `TC-035`, `TC-037`–`TC-040` | Unit, Integration |
| **FR-6.1** | Gateway-Simulator mit Störungen | `TC-048`–`TC-052` | Unit, Integration |
| **Client-Container** | Entitäten, Schlüssel, Registrierung, Weiterleitung | `TC-041`–`TC-047` | Unit |
| **Client-Weboberfläche** | CRUD auf `client/entities` und am Backend, Anmeldung, Prüfungen, Backend-Metadaten | `TC-053`–`TC-063` | Unit |
| **Backend-Weboberfläche** | Auslieferung neben der API | `TC-065` | Unit |
| **NFR Datenbank** | SQLAlchemy-Modelle, relationale & Zeitreihen-Indizes | `TC-011`, `TC-012` | Unit |
| **NFR API & Sicherheit** | OpenAPI-Doku (`/docs`, `/openapi.json`), API-Key-Schutz | `TC-006`–`TC-010` | Unit |
| **NFR Observability** | `/health`, `/ready` (DB/MQTT-Checks) & JSON-Logging | `TC-001`–`TC-005` | Unit |

---

## 3. Übersicht aller Testfälle (`TC-001` bis `TC-065`)

### 3.1 `tests/test_health.py` (NFR Observability)
- **`TC-001`** (`test_health_is_independent_of_dependencies`): `/health` liefert `200 OK`, selbst wenn DB und MQTT ausgefallen sind.
- **`TC-002`** (`test_ready_when_all_dependencies_are_available`): `/ready` liefert `200 OK` mit `status: "ready"`, wenn beide Abhängigkeiten erreichbar sind.
- **`TC-003`** (`test_not_ready_when_a_dependency_is_missing`, 3 parametrisierte Fälle): `/ready` liefert `503 Service Unavailable` bei Datenbankfehler, Datenbank-Timeout oder getrennter MQTT-Verbindung.

### 3.2 `tests/test_logging.py` (NFR Observability)
- **`TC-004`** (`test_formats_message_and_extra_fields_as_json`): Log-Einträge werden als valides JSON inkl. UTC-Zeitstempel und `extra`-Feldern ausgegeben.
- **`TC-005`** (`test_includes_exception_on_a_single_line`): Exceptions werden einzeilig im Feld `exception` serialisiert.

### 3.3 `tests/test_api_v1.py` (FR-1.3, NFR API & Sicherheit)
- **`TC-006`** (`test_v1_rejects_missing_api_key`): Fehlender `X-API-Key` liefert `401 Unauthorized`.
- **`TC-007`** (`test_v1_rejects_invalid_api_key`): Falscher `X-API-Key` liefert `401 Unauthorized`.
- **`TC-008`** (`test_v1_rejects_non_ascii_api_key`): Nicht-ASCII-Schlüssel (z. B. Umlaute) liefert sauber `401` statt `500`.
- **`TC-009`** (`test_v1_accepts_valid_api_key`): Gültiger Schlüssel erhält `200 OK` auf `/api/v1/meta`.
- **`TC-010`** (`test_openapi_docs_and_schema_are_available`): `/docs` und `/openapi.json` sind erreichbar und enthalten Titel, `/api/v1/meta` sowie `APIKeyHeader`.

### 3.4 `tests/test_models.py` (NFR Datenbank, FR-2.3)
- **`TC-011`** (`test_all_expected_tables_are_registered`): Alle 6 Tabellen (`buildings`, `heating_systems`, `gateways`, `alerts`, `commands`, `telemetry`) sind an `Base.metadata` registriert.
- **`TC-012`** (`test_expected_relational_indexes_exist`): Alle erwarteten relationalen Indizes sowie `ix_telemetry_heating_system_id_timestamp_desc` sind definiert.

### 3.5 `tests/test_assets_unit.py` (FR-1.1, FR-1.2, FR-1.3)
- **`TC-013`** (`test_building_crud_archive_filter_and_pagination`): Gebäude-CRUD, Soft-Archivierung (`POST .../archive`), Filter (`is_archived=false`), Paginierung (`limit`, `offset`, `total`) und `404`.
- **`TC-014`** (`test_heating_system_and_gateway_lifecycle`): `404` bei fehlendem Gebäude, Heizungsanlagen-CRUD & Filter, Gateway-Provisionierung, `409 Conflict` bei doppelter Seriennummer, Status-/Firmware-Update und Filterung nach `status=online`.

### 3.6 `tests/test_assets_integration.py` (FR-1.1, FR-1.2, FR-1.3)
- **`TC-015`** (`test_assets_crud_against_timescaledb`): End-to-End CRUD- und Filter-Durchlauf (Gebäude → Heizungsanlage → Gateway) gegen TimescaleDB inkl. Cleanup.

### 3.7 `tests/test_telemetry_unit.py` (FR-2.1, FR-2.2)
- **`TC-016`** (`test_parse_gateway_id`): Extraktion gültiger UUIDs aus `gateways/{gateway_id}/telemetry` sowie Ablehnung ungültiger Topics/UUIDs.
- **`TC-017`** (`test_ingest_valid_duplicate_and_out_of_order`): Gültige Messung setzt Gateway auf `online` und aktualisiert `last_seen_at`; Duplikate werden idempotent ignoriert; ältere Zeitstempel setzen `last_seen_at` nicht zurück.
- **`TC-018`** (`test_ingest_rejects_malformed_and_unknown_without_crashing`): Fehlerhaftes JSON, Werte außerhalb der Grenzwerte, `Infinity`, Zukunfts-Zeitstempel und unbekannte Gateways werden ohne Absturz verworfen.

### 3.8 `tests/test_telemetry_integration.py` (FR-2.1, FR-2.2, FR-2.3)
- **`TC-019`** (`test_telemetry_hypertable_and_idempotent_ingestion`): Prüft die Hypertable in `timescaledb_information.hypertables`, idempotentes Einfügen via `ON CONFLICT DO NOTHING` sowie Gateway-Status/Zeitstempel.

### 3.9 `tests/test_analytics_unit.py` (FR-3.1, FR-3.2)
- **`TC-020`** (`test_telemetry_series_and_range_validation`): Antwortformat, `422` bei `from >= to`, Zeitangaben ohne Zeitzone als UTC und `404` bei unbekannter Anlage.
- **`TC-021`** (`test_efficiency_kpis_for_each_system_type`, 4 parametrisierte Fälle): Effizienz-KPIs und CO₂-Berechnung für alle 4 Anlagentypen (`gas`, `heat_pump`, `district_heating`, `hybrid`).
- **`TC-022`** (`test_efficiency_handles_empty_telemetry`): Leerer Zeitraum liefert `null` bzw. `0.0` statt eines Fehlers.

### 3.10 `tests/test_analytics_integration.py` (FR-3.1, FR-3.2)
- **`TC-023`** (`test_analytics_time_bucket_and_efficiency_against_timescaledb`): Prüft `time_bucket` (`1h`), ΔT, Energie, CO₂, Laufzeitberechnung (Lücken > 15 min zählen nicht) und halboffene Obergrenze (`< to`) gegen TimescaleDB.

### 3.11 `tests/test_alerts_unit.py` (FR-4.1)
- **`TC-024`** (`test_pressure_rule`, 4 parametrisierte Fälle): Grenzwerte 1,0 und 1,1 bar.
- **`TC-025`** (`test_flow_temp_rule`, 5 parametrisierte Fälle): zu kalt, Aufheizphase, innerhalb der Toleranz, inaktiv, ohne Sollwert.
- **`TC-026`** (`test_gateway_monitor_waits_until_backend_was_listening`): Nach Start und Broker-Ausfall wird erst nach einem vollen Timeout geprüft.
- **`TC-027`** (`test_only_new_telemetry_is_evaluated`): Duplikate und ungültige Nachrichten werden nicht ausgewertet.

### 3.12 `tests/test_alerts_integration.py` (FR-4.1, FR-4.2)
- **`TC-028`** (`test_low_pressure_alert_lifecycle`): Genau ein Alarm bei wiederholter Störung, keine Auflösung durch ältere Messwerte, automatische Auflösung, neuer Alarm bei erneuter Störung.
- **`TC-029`** (`test_concurrent_faults_open_a_single_alert`): Acht parallele Störungsmeldungen erzeugen einen Alarm.
- **`TC-030`** (`test_flow_temp_alert_needs_uninterrupted_violation`): Alarm erst nach 15 Minuten ohne Unterbrechung, Auflösung erst bei erreichtem Sollwert.
- **`TC-031`** (`test_gateway_timeout_lifecycle`): Gateway wird `offline`, ein Alarm entsteht und löst sich bei neuer Telemetrie auf.
- **`TC-032`** (`test_alert_api_list_and_acknowledge`): Filter, gespeicherte und wiederholte Bestätigung, `409` bei aufgelösten und `404` bei unbekannten Alarmen.
- **`TC-064`** (`test_archived_gateway_is_retired`): Ein archiviertes Gateway löst keinen Ausfallalarm mehr aus, nimmt weder Befehle noch Telemetrie an und gibt seine Seriennummer frei.

### 3.13 `tests/test_commands_unit.py` (FR-5.1, FR-5.2)
- **`TC-033`** (`test_invalid_commands_are_rejected`, 8 parametrisierte Fälle): Grenzwerte, `NaN`, unbekannte Felder und Typen, unvollständige oder widersprüchliche Nachtabsenkung.
- **`TC-034`** (`test_command_is_logged_and_published`): Topic, Nachrichteninhalt, Audit-Eintrag und Status `sent`.
- **`TC-035`** (`test_publish_problems_are_visible_in_audit_log`): Ohne Broker `failed`, bei unklarer Zustellung `pending`, keine Pufferung für später.
- **`TC-036`** (`test_target_gateway_must_be_unambiguous`): Auswahl des Gateways, fremde, fehlende und mehrere Gateways, archivierte Anlage.
- **`TC-037`** (`test_malformed_acks_are_rejected`): Ungültige Topics, Nachrichten und Statuswerte werden verworfen.

### 3.14 `tests/test_commands_integration.py` (FR-5.1, FR-5.2, FR-4.1)
- **`TC-038`** (`test_ack_transitions_and_target_update`): Nur die erste Antwort des richtigen Gateways zählt; verspätete Bestätigungen überschreiben keinen neueren Sollwert.
- **`TC-039`** (`test_raised_target_restarts_flow_temp_grace`): Nach einer Sollwerterhöhung beginnt die Karenzzeit der Vorlauf-Regel neu.
- **`TC-040`** (`test_command_roundtrip_over_broker`): REST → Mosquitto → simuliertes Gateway → Antwort → Audit-Log, für `acknowledged` und `failed`. Wird ohne Mosquitto übersprungen.

### 3.15 `tests/test_client_unit.py` (Client-Container)
- **`TC-041`** (`test_seed_creates_entities_once`): Vorlage wird einmalig kopiert, `.env` ist nur für den Besitzer lesbar, Pfade in der ID werden nicht aufgelöst.
- **`TC-042`** (`test_registration_uses_entity_keys_and_backend_ids`): Reihenfolge, Schlüssel je Entität, Backend-IDs, keine Duplikate, Neuanlage nach Datenbank-Reset.
- **`TC-043`** (`test_failed_registration_is_recorded_and_retryable`): Fehler stehen im Status, ein korrigierter Schlüssel gilt ohne Neustart, defekte Dateien blockieren andere Entitäten nicht.
- **`TC-044`** (`test_incoming_requests_need_the_key_of_the_entity`): Jede Entität akzeptiert nur ihren eigenen Schlüssel, ohne Schlüssel ist sie gesperrt.
- **`TC-045`** (`test_settings_are_validated_and_persisted`): Gültige Änderungen werden gespeichert, ungültige und Zuordnungen mit `422` abgelehnt.
- **`TC-046`** (`test_command_is_routed_to_the_related_system`): Befehl erreicht nur die zugehörige Anlage, Wiederholungen werden erkannt, ungültige Befehle ergeben `failed`.
- **`TC-047`** (`test_mqtt_command_is_routed_by_backend_id`): Weiterleitung und Bestätigung über MQTT, fremde und defekte Nachrichten werden ignoriert.

### 3.16 `tests/test_simulator_unit.py` (FR-6.1)
- **`TC-048`** (`test_normal_operation_is_valid_and_raises_no_alarm`, 2 parametrisierte Fälle): 24 Stunden Normalbetrieb ergeben gültige Telemetrie ohne Fehlalarm, auch mit Nachtabsenkung.
- **`TC-049`** (`test_pressure_drop_crosses_limit_and_recovers`): Eine Störung unterschreitet die Alarmgrenze und erholt sich.
- **`TC-050`** (`test_target_and_night_setback_change_the_flow_temperature`): Sollwert und Nachtabsenkung wirken auf den Vorlauf, auch über Mitternacht.
- **`TC-051`** (`test_simulator_sends_only_for_registered_gateways`): Nur registrierte Gateways senden, defekte Dateien stören andere nicht, nicht zugestellter Verbrauch bleibt erhalten.

### 3.17 `tests/test_simulator_integration.py` (FR-6.1, FR-2.1, FR-4.1)
- **`TC-052`** (`test_simulated_pressure_drop_opens_and_resolves_alert`): Simulator → Mosquitto → Backend → TimescaleDB im Zeitraffer, der Alarm öffnet sich genau einmal und löst sich auf. Wird ohne Mosquitto übersprungen.

### 3.18 `tests/test_client_ui.py` (Client-Weboberfläche)
- **`TC-053`** (`test_ui_api_requires_its_own_key`): Ohne oder mit falschem Schlüssel `401`, auch mit dem Schlüssel einer Entität. Ein leerer `UI_API_KEY` sperrt die API.
- **`TC-054`** (`test_crud_changes_folder_and_json`): Anlegen, Ändern und Löschen wirken auf Ordner und `entity.json`. Die `.env` ist geschützt, Schlüssel erscheinen nicht in Antworten, gleiche Namen überschreiben nichts.
- **`TC-055`** (`test_invalid_input_names_the_fields`): Ungültige Eingaben, unbekannte Zuordnungen und doppelte Seriennummern nennen das Feld und ändern nichts.
- **`TC-056`** (`test_relations_are_protected`): Verwendete Entitäten sind nicht löschbar, Zuordnungen nach der Registrierung nicht änderbar.
- **`TC-057`** (`test_broken_files_and_deleted_examples`): Defekte Dateien werden angezeigt und sind löschbar, gelöschte Beispiele kehren nicht zurück.
- **`TC-058`** (`test_ui_is_served_next_to_the_api`): Oberfläche und API teilen sich einen Port, Dateien außerhalb des Builds sind nicht abrufbar.
- **`TC-059`** (`test_folder_names_are_safe`, 4 parametrisierte Fälle): Ordnernamen enthalten keine Umlaute und keine Pfade.
- **`TC-060`** (`test_backend_meta_proxy`): Die Metadaten werden mit dem Backend-Schlüssel abgefragt und weitergegeben, ohne UI-Schlüssel `401`.
- **`TC-061`** (`test_building_crud_syncs_with_backend`): Anlegen, Ändern und Löschen eines Gebäudes senden die passenden Anfragen an das Backend.
- **`TC-062`** (`test_heating_system_crud_syncs_with_backend`): Dasselbe für Heizungsanlagen mit `building_id`, die Nachtabsenkung bleibt lokal.
- **`TC-063`** (`test_gateway_crud_syncs_with_backend`): Dasselbe für Gateways mit `heating_system_id`. Lehnt das Backend ab, entsteht kein Ordner.

### 3.19 `tests/test_backend_ui.py` (Backend-Weboberfläche)
- **`TC-065`** (`test_ui_is_served_without_changing_the_api`): Mit gebauter Oberfläche leitet `/` nach `/ui/` weiter, die API bleibt unverändert.

---

## 4. Aktuelle Abdeckungslücken und Ausblick

- **Intervalle `raw`, `5m` und `1d`:** Automatisiert gegen die Datenbank getestet ist aktuell `1h`.
- **Zusammenspiel der Container:** `scripts/demo_check.py` prüft in der CI den kompletten Stack mit leerer Datenbank: Live-Daten, Befehlsbestätigung und einen Alarm samt Auflösung. Broker- und Datenbankausfälle sind dort nicht abgedeckt.
- **React-Komponenten:** Es gibt keine automatisierten Oberflächentests. Die CI baut beide Oberflächen nur, einschließlich Typprüfung.
- **Testabdeckung:** Sie wird nicht gemessen.
