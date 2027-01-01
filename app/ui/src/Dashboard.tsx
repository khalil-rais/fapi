import { useEffect, useState } from "react";
import { AlertsTable } from "./AlertsTable";
import { ApiError, type Alert, type Gateway, type HeatingSystem } from "./api";
import { Charts, MIN_PRESSURE_BAR } from "./Charts";
import { formatNumber, formatTime, loadMetrics, type Metrics, RANGES, type RangeKey } from "./metrics";

interface Props {
  apiKey: string;
  system: HeatingSystem;
  range: RangeKey;
  onUnauthorized: (message: string) => void;
}

function Tile({ label, value, danger }: { label: string; value: string; danger?: boolean }) {
  return (
    <div className="col-6 col-md-4 col-xl">
      <div className={`card shadow-sm h-100 ${danger ? "border-danger" : ""}`}>
        <div className="card-body py-3">
          <div className="small text-body-secondary">{label}</div>
          <div className={`fs-5 fw-semibold ${danger ? "text-danger" : ""}`}>{value}</div>
        </div>
      </div>
    </div>
  );
}

function GatewayBadge({ gateway }: { gateway: Gateway }) {
  const online = gateway.status === "online";
  const seen = gateway.last_seen_at
    ? `zuletzt ${formatTime(gateway.last_seen_at, "full", false)}`
    : "noch keine Daten";
  return (
    <span className="small">
      <span className={`badge me-1 ${online ? "text-bg-success" : "text-bg-secondary"}`}>
        {online ? "Online" : "Offline"}
      </span>
      {gateway.serial_number}, {seen}
    </span>
  );
}

/** Wird je Anlage und Zeitraum neu eingehängt (`key`), zeigt also nie fremde Werte. */
export function Dashboard({ apiKey, system, range, onUnauthorized }: Props) {
  const [metrics, setMetrics] = useState<Metrics | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    let timer: number | undefined;

    async function refresh() {
      try {
        setMetrics(await loadMetrics(apiKey, system.id, range, controller.signal));
        setError("");
      } catch (reason) {
        if (controller.signal.aborted) return;
        if (reason instanceof ApiError && reason.status === 401) {
          onUnauthorized(reason.message);
          return;
        }
        setError(reason instanceof Error ? reason.message : String(reason));
      }
      // Erst nach der Antwort planen, damit sich langsame Anfragen nicht stapeln.
      if (!controller.signal.aborted) timer = window.setTimeout(refresh, RANGES[range].refresh);
    }

    void refresh();
    return () => {
      controller.abort();
      window.clearTimeout(timer);
    };
  }, [apiKey, system.id, range, onUnauthorized]);

  const alert = error && (
    <div role="alert" className="alert alert-danger">
      {error} {metrics && "Die Anzeige ist nicht aktuell."}
    </div>
  );
  if (!metrics) {
    return alert || <p className="text-body-secondary">Messwerte werden geladen …</p>;
  }

  const { latest, efficiency, gateways, alerts } = metrics;

  function handleAlertUpdated(updated: Alert) {
    setMetrics((current) =>
      current
        ? {
            ...current,
            alerts: {
              ...current.alerts,
              items: current.alerts.items.map((item) => (item.id === updated.id ? updated : item)),
            },
          }
        : current,
    );
  }
  return (
    <>
      {alert}
      <div className="d-flex flex-wrap gap-3 mb-3 align-items-center">
        {gateways.map((gateway) => (
          <GatewayBadge key={gateway.id} gateway={gateway} />
        ))}
        {gateways.length === 0 && <span className="small">Kein Gateway zugeordnet.</span>}
        <span className="small text-body-secondary ms-auto">
          Stand {formatTime(metrics.to, "full", false)}
        </span>
      </div>

      <h2 className="h6">Aktuelle Messwerte</h2>
      {latest ? (
        <div className="row g-3 mb-4">
          <Tile label="Vorlauf" value={formatNumber(latest.avg_flow_temp_c, "°C")} />
          <Tile label="Vorlauf-Sollwert" value={formatNumber(system.target_flow_temp_c, "°C")} />
          <Tile label="Rücklauf" value={formatNumber(latest.avg_return_temp_c, "°C")} />
          <Tile label="Außen" value={formatNumber(latest.avg_outdoor_temp_c, "°C")} />
          <Tile
            label="Anlagendruck"
            value={formatNumber(latest.avg_pressure_bar, "bar", 2)}
            danger={latest.avg_pressure_bar < MIN_PRESSURE_BAR}
          />
          <Tile label="Brenner / Verdichter" value={latest.active_ratio > 0 ? "An" : "Aus"} />
        </div>
      ) : (
        <div className="alert alert-warning">In den letzten 5 Minuten kamen keine Messwerte an.</div>
      )}

      <h2 className="h6">Auswertung: {RANGES[range].label}</h2>
      {efficiency.sample_count > 0 ? (
        <>
          <div className="row g-3 mb-3">
            <Tile label="Energie" value={formatNumber(efficiency.total_energy_kwh, "kWh")} />
            <Tile label="CO₂ (geschätzt)" value={formatNumber(efficiency.estimated_co2_kg, "kg")} />
            <Tile label="Laufzeit" value={formatNumber(efficiency.runtime_hours, "h")} />
            <Tile label="Ø Spreizung" value={formatNumber(efficiency.avg_delta_t_c, "K")} />
            <Tile label="Messwerte" value={efficiency.sample_count.toLocaleString("de-DE")} />
          </div>
          <Charts metrics={metrics} range={range} />
        </>
      ) : (
        <div className="alert alert-info">Für diesen Zeitraum liegen keine Messwerte vor.</div>
      )}

      <AlertsTable
        apiKey={apiKey}
        alerts={alerts}
        onUpdated={handleAlertUpdated}
        onUnauthorized={onUnauthorized}
      />
    </>
  );
}
