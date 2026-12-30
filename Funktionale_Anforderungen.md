# ThermoPilot: Funktionale Anforderungen

**Projekt:** ThermoPilot, ein Backend für IoT-Heizungstelemetrie, Fehlererkennung und Fernoptimierung
**Bezug:** Mini-Projekt passend zur Stellenausschreibung *Backend Engineer (m/w/d)*.

---

## Zielsetzung

Ein fokussierter Backend-Service, der Live-Sensordaten von simulierten Gateways im Heizungsraum über **MQTT** entgegennimmt, Zeitreihendaten in **TimescaleDB** speichert, eine versionierte **FastAPI**-REST-API für Analysen und Störungsmanagement bereitstellt und Optimierungsbefehle an die Gateways zurücksendet.

---

## Begriffsdefinitionen

- **Gebäude (`Building`):** Eine physische Immobilie (z. B. Wohngebäude, Gewerbeobjekt oder Liegenschaft) mit Stammdaten wie Name, Adresse, Ort und Postleitzahl. Ein Gebäude bildet die oberste organisatorische Einheit und kann eine oder mehrere Heizungsanlagen enthalten.
- **Heizungsanlage (`HeatingSystem`):** Die technische Wärmeerzeugungsanlage innerhalb eines Gebäudes (z. B. Gaszentralheizung `gas`, Wärmepumpe `heat_pump`, Fernwärmestation `district_heating` oder Hybridanlage `hybrid`). Sie besitzt technische Merkmale wie Nennleistung, Standort im Gebäude (z. B. Heizungsraum Nord) und Vorlauf-Solltemperatur. Auf Ebene der Heizungsanlage werden Telemetriedaten ausgewertet, Störungen erkannt und Optimierungen gesteuert.
- **IoT-Gateway (`Gateway`):** Ein im Heizungsraum installiertes Hardware- oder Kommunikationsgerät mit eindeutiger Seriennummer und Firmware-Version, das eine Heizungsanlage mit dem ThermoPilot-Backend verbindet. Es erfasst Live-Messwerte der Anlage, sendet diese per MQTT an das Backend und nimmt im Gegenzug Fernoptimierungsbefehle entgegen und bestätigt deren Ausführung.
- **Vorlauftemperatur (`flow_temp_c`):** Temperatur des erwärmten Heizwassers in °C, das die Heizungsanlage in Richtung der Heizkörper bzw. Fußbodenheizung verlässt. Sie ist die zentrale Regelgröße für die Wärmeversorgung und Grundlage für Effizienz- und Störungsprüfungen.
- **Rücklauftemperatur (`return_temp_c`):** Temperatur des abgekühlten Heizwassers in °C, das aus dem Heizkreis zurück zur Heizungsanlage fließt. Die Differenz zur Vorlauftemperatur (ΔT = `flow_temp_c - return_temp_c`) zeigt an, wie effizient die Wärme im Gebäude abgegeben wurde.
- **Außentemperatur (`outdoor_temp_c`):** Gemessene Umgebungstemperatur außerhalb des Gebäudes in °C. Sie dient als Bezugsgröße für witterungsgeführte Heizkurven und zur Einordnung des Energiebedarfs.
- **Anlagendruck (`pressure_bar`):** Hydraulischer Wasserdruck im geschlossenen Heizkreislauf in Bar. Ein zu niedriger Druck (z. B. `< 1.0 bar`) deutet auf Wasserverlust oder eine Leckage hin und löst eine Störungsmeldung aus.
- **Energieverbrauch (`energy_kwh`):** Gemessene bzw. aufgenommene Energiemenge der Heizungsanlage in Kilowattstunden (kWh) im jeweiligen Messintervall. Bildet die Basis für Verbrauchsanalysen und CO₂-Berechnungen.
- **Brenner- bzw. Verdichterstatus (`is_active`):** Boolescher Betriebszustand (`true`/`false`), der angibt, ob der Wärmeerzeuger (Brenner bei Gasheizungen, Verdichter bei Wärmepumpen) zum Messzeitpunkt aktiv Wärme erzeugt. Wird für Laufzeitberechnungen und Störungsregeln genutzt.

---

## 1. Anlagen- und Gateway-Verwaltung (REST + PostgreSQL)

- **FR-1.1 Gebäude- und Heizungsanlagen-CRUD:** Gebäude und Heizungsanlagen anlegen, aktualisieren, auflisten und archivieren. Metadaten umfassen den Anlagentyp (`gas`, `heat_pump`, `district_heating`, `hybrid`), die Nennleistung und den Standort.
- **FR-1.2 Gateway-Provisionierung:** IoT-Gateways einer Heizungsanlage zuordnen. Status (`online`, `offline`), Firmware-Version und Zeitstempel `last_seen_at` speichern.
- **FR-1.3 API-Versionierung und Filterung:** Alle Endpunkte unter `/api/v1/...` bereitstellen, mit Paginierung und Filtern (z. B. nach Gebäude, Anlagentyp oder Status).

## 2. MQTT-Telemetrieaufnahme und -verarbeitung (MQTT + TimescaleDB)

- **FR-2.1 Telemetrie-Subscription:** Die MQTT-Topics der Gateways abonnieren (z. B. `gateways/{gateway_id}/telemetry`) und JSON-Nutzdaten mit zeitgestempelten Messwerten aufnehmen:
  - Vorlauftemperatur (`flow_temp_c`) und Rücklauftemperatur (`return_temp_c`)
  - Außentemperatur (`outdoor_temp_c`)
  - Anlagendruck (`pressure_bar`)
  - Energieverbrauch (`energy_kwh`) und Brenner- bzw. Verdichterstatus (`is_active`)
- **FR-2.2 Validierung und Idempotenz:** Eingehende Nutzdaten mit Pydantic validieren. Fehlerhafte Nachrichten verwerfen oder protokollieren, ohne dass der Consumer abstürzt. Doppelte sowie leicht unsortierte Zeitstempel sauber behandeln.
- **FR-2.3 Zeitreihenspeicherung:** Telemetrie in einer TimescaleDB-Hypertable speichern, indiziert nach `(heating_system_id, timestamp DESC)`.

## 3. Betriebsanalysen und CO₂-/Effizienzberichte (TimescaleDB + REST)

- **FR-3.1 Zeitgruppierte Abfragen:** Rohdaten oder aggregierte Telemetrie für einen Zeitraum abfragen (`from`, `to`, `interval` wie `5m`, `1h`, `1d`) mithilfe von `time_bucket` bzw. Continuous Aggregates.
- **FR-3.2 Effizienzkennzahlen:** Pro Anlage folgende Kennzahlen berechnen:
  - Mittleres ΔT (`flow_temp_c - return_temp_c`)
  - Laufzeitstunden
  - Gesamtenergieverbrauch
  - Geschätzte CO₂-Emissionen auf Basis anlagentypspezifischer Emissionsfaktoren

## 4. Automatische Fehlererkennung und Alarmierung (Regel-Engine + REST)

- **FR-4.1 Schwellenwert- und Anomalieregeln:** Eingehende Telemetrie automatisch auswerten (oder periodisch prüfen), um Störungen zu erkennen, z. B.:
  - Niedriger Anlagendruck (z. B. `< 1.0 bar`)
  - Vorlauftemperatur fällt unter den Sollwert, während der Brenner aktiv ist
  - Gateway-Heartbeat-Timeout (keine Telemetrie seit `N` Minuten)
- **FR-4.2 Alarm-Lebenszyklus:** Alarme mit Schweregrad (`warning`, `critical`) anlegen. Aktive Alarme für dieselbe Störung deduplizieren. Alarme automatisch auflösen, wenn die Messwerte wieder normal sind. Betreiber können Alarme per REST bestätigen (`POST /api/v1/alerts/{id}/acknowledge`).

## 5. Fernoptimierung und „Auto-Pilot“-Befehle (REST → MQTT)

- **FR-5.1 Befehlsversand:** Betreiber oder eine automatisierte Optimierungsregel können Parameteränderungen per REST an eine Heizungsanlage senden (z. B. Solltemperatur des Vorlaufs anpassen oder Nachtabsenkung aktivieren). Der Befehl wird als Nachricht an `gateways/{gateway_id}/commands` veröffentlicht.
- **FR-5.2 Befehlsverfolgung und Bestätigung:** Den Befehlsstatus (`pending` → `sent` → `acknowledged` / `failed`) verfolgen, indem `gateways/{gateway_id}/commands/ack` abonniert wird. Alle Parameteränderungen werden als Audit-Log gespeichert.

## 6. Simuliertes IoT-Gateway (Demo- und Testwerkzeug)

- **FR-6.1 Gateway-Simulator:** Ein eigenständiges Python-Skript simuliert 2–3 Heizungsanlagen, die alle paar Sekunden realistische Telemetrie über MQTT senden. Gelegentlich wird eine Störung eingespielt (z. B. ein Druckabfall), und eingehende Optimierungsbefehle werden bestätigt.

---

## Nichtfunktionale Anforderungen (Abgleich mit der Stellenausschreibung)

- **Datenbank und Migrationen:** SQLAlchemy bzw. SQLModel mit Alembic-Migrationen sowie relationale und zeitreihenspezifische Indizes.
- **API-Qualität:** Versionierte FastAPI-Routen, saubere Schichtung (Service-/Repository-Layer), automatisch generierte OpenAPI-Dokumentation sowie API-Key- oder JWT-Authentifizierung.
- **Testing:** `pytest`-Unit-Tests für Geschäftslogik, Störungsregeln und Payload-Validierung sowie Integrationstests für API und PostgreSQL/TimescaleDB.
- **Observability:** Strukturiertes JSON-Logging sowie die Endpunkte `/health` und `/ready`, die die Erreichbarkeit von Datenbank und MQTT prüfen.
- **Containerisierung und CI:** `Dockerfile` und `docker-compose.yml` mit FastAPI-App, TimescaleDB, Eclipse-Mosquitto-MQTT-Broker und Simulator. Eine CI-Pipeline (GitLab CI oder GitHub Actions) führt Linting, Typprüfung und Tests aus.
- **Sicherheit und Clean Code:** Eingaben strikt validieren, Secrets nicht im Repository speichern und eine nachvollziehbare Dokumentation der Architekturentscheidungen pflegen.
