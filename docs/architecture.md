# Architekturentscheidungen

Dieses Dokument hält fest, **warum** ThermoPilot so aufgebaut ist. Wie die Teile funktionieren, beschreibt das [Technische Handbuch](Technologie_Handbuch.md).

## 1. TimescaleDB für Stammdaten und Zeitreihen
- **Entscheidung:** Eine Datenbank für beides, Messwerte liegen in einer Hypertable.
- **Grund:** Auswertungen verknüpfen Messwerte mit Anlagendaten. Eine getrennte Zeitreihendatenbank bräuchte einen zweiten Betrieb und eine Synchronisation.
- **Preis:** Schreiblast und Stammdaten teilen sich eine Instanz. Aufbewahrungsfristen und Continuous Aggregates fehlen noch.

## 2. MQTT zwischen Backend und Gateways
- **Entscheidung:** Telemetrie und Befehle laufen über Mosquitto mit QoS 1, REST ist für Betreiber.
- **Grund:** Gateways stehen meist hinter Routern. Sie bauen die Verbindung selbst auf und brauchen keinen offenen Port.
- **Preis:** QoS 1 kann Nachrichten doppelt zustellen. Messwerte sind deshalb über `(heating_system_id, timestamp)` und Befehle über `command_id` idempotent.

## 3. MQTT-Verarbeitung im API-Prozess
- **Entscheidung:** Kein eigener Worker und keine Warteschlange.
- **Grund:** Für die Demo genügt ein Prozess, der Aufbau bleibt überschaubar.
- **Preis:** Telemetrie geht verloren, während API oder Datenbank ausfallen. Mehrere API-Instanzen würden jede Nachricht mehrfach verarbeiten. Die Daten blieben durch die Idempotenz korrekt, die Last stiege aber.

## 4. Schichten mit `Protocol`-Schnittstellen
- **Entscheidung:** `api/` → `services/` → `repositories/`. Services kennen weder HTTP noch SQL.
- **Grund:** REST und MQTT nutzen dieselbe Logik, und Unit-Tests kommen ohne Datenbank aus.
- **Preis:** Mehr Dateien und etwas doppelte Signaturen.

## 5. Deduplizierung von Alarmen in der Datenbank
- **Entscheidung:** Ein partieller eindeutiger Index erlaubt höchstens einen offenen Alarm je Störung.
- **Grund:** Nachrichten werden parallel verarbeitet. Eine Prüfung im Code allein ließe doppelte Alarme zu.
- **Preis:** Die Regel steckt im Schema, Änderungen brauchen eine Migration.

## 6. Befehle: erst protokollieren, nie nachsenden
- **Entscheidung:** Ein Befehl wird vor dem Versand gespeichert. Ist der Broker nicht erreichbar, gilt er als `failed`.
- **Grund:** Das Audit-Log bleibt lückenlos, und ein veralteter Sollwert erreicht die Anlage nicht Stunden später.
- **Preis:** Der Betreiber muss selbst wiederholen. Antwortet ein Gateway nie, bleibt der Befehl `sent`.

## 7. Client-Entitäten als Dateien
- **Entscheidung:** Jede Entität ist ein Ordner mit `entity.json` und `.env`. Der Simulator liest sie nur.
- **Grund:** Einstellungen, Status und Schlüssel sind ohne Datenbank einsehbar und änderbar.
- **Preis:** Nur ein schreibender Prozess ist möglich, und für viele Entitäten ist das Verfahren nicht gedacht.

## 8. Ein gemeinsamer API-Key
- **Entscheidung:** Das Backend prüft einen Schlüssel im Header `X-API-Key`, ohne Benutzer und Rollen.
- **Grund:** Die Anforderungen verlangen API-Key oder JWT, für die Demo genügt die einfachere Variante.
- **Preis:** `issued_by` im Audit-Log ist eine Selbstauskunft. Vor einem Produktivbetrieb sind Benutzer, Schlüssel je Client sowie TLS und Anmeldung am Broker nötig.

## 9. Migrationen als eigener Compose-Service
- **Entscheidung:** `migrate` läuft einmal vor der API.
- **Grund:** `docker compose up` genügt auch bei leerer Datenbank, und mehrere API-Instanzen würden nicht gleichzeitig migrieren.
- **Preis:** Schlägt eine Migration fehl, startet die API nicht.

## 10. Weboberfläche des Clients: erst das Backend, dann die Dateien
- **Entscheidung:** Die React-Oberfläche spricht nur mit dem Client. Dieser sendet Änderungen an das Backend und schreibt danach `client/entities/`.
- **Grund:** Lehnt das Backend ab, bleibt lokal alles unverändert. Backend-Schlüssel bleiben auf dem Server, und CORS ist nicht nötig.
- **Preis:** Ohne Backend sind registrierte Einträge nicht änderbar. Eine gemeinsame Transaktion gibt es nicht.

## 11. Gateways archivieren statt löschen
- **Entscheidung:** `is_archived` wie bei Gebäuden und Anlagen. Die Seriennummer ist nur unter aktiven Gateways eindeutig.
- **Grund:** Ein Löschen entfernte per `ON DELETE CASCADE` auch Befehle und Messwerte, das Audit-Log wäre lückenhaft.
- **Preis:** Ein erneut angelegtes Gerät erhält eine neue ID, seine Historie verteilt sich auf zwei Einträge.

## 12. Backend-Weboberfläche nutzt die vorhandene API
- **Entscheidung:** Die Oberfläche unter `/ui/` liest über `/api/v1` und meldet sich mit dem `API_KEY` an. Eigene Endpunkte hat sie nicht.
- **Grund:** Es gibt nur einen Weg zu den Daten, und CORS ist nicht nötig, weil das Backend die Dateien selbst ausliefert.
- **Preis:** Der Schlüssel liegt im Browser und erlaubt auch Änderungen und Befehle. Ein reiner Lesezugriff bräuchte eigene Rechte.
