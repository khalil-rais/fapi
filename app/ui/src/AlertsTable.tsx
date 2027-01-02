import { Fragment, useEffect, useState } from "react";
import { ApiError, api, type Alert, type AlertList, type HeatingSystem } from "./api";
import { formatTime } from "./metrics";

const ALERTS_REFRESH = 10_000;

export interface SystemOption extends HeatingSystem {
  label: string;
}

interface Props {
  apiKey: string;
  systems: SystemOption[];
  onUnauthorized: (message: string) => void;
}

const STATUS_META: Record<Alert["status"], { label: string; badge: string }> = {
  active: { label: "Aktiv", badge: "text-bg-danger" },
  acknowledged: { label: "Bestätigt", badge: "text-bg-warning" },
  resolved: { label: "Aufgelöst", badge: "text-bg-secondary" },
};

const SEVERITY_META: Record<Alert["severity"], { label: string; badge: string }> = {
  critical: { label: "Kritisch", badge: "text-bg-danger" },
  warning: { label: "Warnung", badge: "text-bg-warning" },
};

const RULE_LABELS: Record<Alert["rule_code"], string> = {
  low_pressure: "Niedriger Druck",
  flow_temp_below_target: "Vorlauf unter Sollwert",
  gateway_timeout: "Gateway-Timeout",
};

function AlertDetails({
  apiKey,
  alertId,
  systemLabels,
  onUnauthorized,
}: {
  apiKey: string;
  alertId: string;
  systemLabels: Map<string, string>;
  onUnauthorized: Props["onUnauthorized"];
}) {
  const [alert, setAlert] = useState<Alert | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    api
      .alert(apiKey, alertId, controller.signal)
      .then((result) => {
        if (!controller.signal.aborted) setAlert(result);
      })
      .catch((reason: unknown) => {
        if (controller.signal.aborted) return;
        if (reason instanceof ApiError && reason.status === 401) onUnauthorized(reason.message);
        else setError(reason instanceof Error ? reason.message : String(reason));
      });
    return () => controller.abort();
  }, [apiKey, alertId, onUnauthorized]);

  if (error) {
    return (
      <div role="alert" className="alert alert-danger mb-0">
        {error}
      </div>
    );
  }
  if (!alert) return <p className="text-body-secondary mb-0">Eigenschaften werden geladen …</p>;

  const status = STATUS_META[alert.status];
  const severity = SEVERITY_META[alert.severity];

  return (
    <>
      <h3 className="h6 mb-3">Eigenschaften des Alarms</h3>
      <dl className="row mb-0 small">
        <dt className="col-sm-3 text-body-secondary">ID</dt>
        <dd className="col-sm-9">
          <code>{alert.id}</code>
        </dd>
        <dt className="col-sm-3 text-body-secondary">Status</dt>
        <dd className="col-sm-9">
          <span className={`badge ${status.badge}`}>{status.label}</span>
        </dd>
        <dt className="col-sm-3 text-body-secondary">Schweregrad</dt>
        <dd className="col-sm-9">
          <span className={`badge ${severity.badge}`}>{severity.label}</span>
        </dd>
        <dt className="col-sm-3 text-body-secondary">Regel</dt>
        <dd className="col-sm-9">
          {RULE_LABELS[alert.rule_code]}{" "}
          <code className="ms-1 text-body-secondary">({alert.rule_code})</code>
        </dd>
        <dt className="col-sm-3 text-body-secondary">Heizungsanlage</dt>
        <dd className="col-sm-9">
          {systemLabels.get(alert.heating_system_id) ?? "–"}{" "}
          <code className="ms-1 text-body-secondary">({alert.heating_system_id})</code>
        </dd>
        <dt className="col-sm-3 text-body-secondary">Gateway-ID</dt>
        <dd className="col-sm-9">{alert.gateway_id ? <code>{alert.gateway_id}</code> : "–"}</dd>
        <dt className="col-sm-3 text-body-secondary">Meldung</dt>
        <dd className="col-sm-9">{alert.message}</dd>
        <dt className="col-sm-3 text-body-secondary">Ausgelöst</dt>
        <dd className="col-sm-9">{formatTime(alert.triggered_at, "full", false)}</dd>
        <dt className="col-sm-3 text-body-secondary">Bestätigt</dt>
        <dd className="col-sm-9">
          {alert.acknowledged_at ? formatTime(alert.acknowledged_at, "full", false) : "–"}
        </dd>
        <dt className="col-sm-3 text-body-secondary">Aufgelöst</dt>
        <dd className="col-sm-9 mb-0">
          {alert.resolved_at ? formatTime(alert.resolved_at, "full", false) : "–"}
        </dd>
      </dl>
    </>
  );
}

export function AlertsTable({ apiKey, systems, onUnauthorized }: Props) {
  const [systemFilter, setSystemFilter] = useState("");
  const [openId, setOpenId] = useState("");
  const [alerts, setAlerts] = useState<AlertList | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [updatedAt, setUpdatedAt] = useState<number | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    let timer: number | undefined;

    async function refresh() {
      try {
        const result = await api.alerts(apiKey, systemFilter || undefined, controller.signal);
        setAlerts(result);
        setUpdatedAt(Date.now());
        setError("");
      } catch (reason) {
        if (controller.signal.aborted) return;
        if (reason instanceof ApiError && reason.status === 401) {
          onUnauthorized(reason.message);
          return;
        }
        setError(reason instanceof Error ? reason.message : String(reason));
      }
      if (!controller.signal.aborted) timer = window.setTimeout(refresh, ALERTS_REFRESH);
    }

    void refresh();
    return () => {
      controller.abort();
      window.clearTimeout(timer);
    };
  }, [apiKey, systemFilter, onUnauthorized]);

  async function acknowledge(alertId: string) {
    setBusyId(alertId);
    setError("");
    try {
      const updated = await api.acknowledgeAlert(apiKey, alertId);
      setAlerts((current) =>
        current
          ? {
              ...current,
              items: current.items.map((item) => (item.id === updated.id ? updated : item)),
            }
          : current,
      );
    } catch (reason) {
      if (reason instanceof ApiError && reason.status === 401) {
        onUnauthorized(reason.message);
        return;
      }
      setError(reason instanceof Error ? reason.message : String(reason));
    } finally {
      setBusyId(null);
    }
  }

  const systemLabels = new Map(systems.map((item) => [item.id, item.label]));
  const activeCount = alerts?.items.filter((item) => item.status === "active").length ?? 0;
  const columnCount = systemFilter ? 7 : 8;

  return (
    <section>
      <div className="row g-3 mb-3 align-items-end">
        <div className="col-md-6 col-lg-4">
          <label htmlFor="alert-system-filter" className="form-label">
            Heizungsanlage
          </label>
          <select
            id="alert-system-filter"
            className="form-select"
            value={systemFilter}
            onChange={(event) => {
              setSystemFilter(event.target.value);
              setOpenId("");
            }}
          >
            <option value="">Alle Heizungsanlagen</option>
            {systems.map((item) => (
              <option key={item.id} value={item.id}>
                {item.label}
              </option>
            ))}
          </select>
        </div>
        <div className="col d-flex align-items-center justify-content-between gap-2">
          <div>
            {activeCount > 0 && (
              <span className="badge text-bg-danger">{activeCount} aktiv</span>
            )}
            {alerts && alerts.total > alerts.items.length && (
              <span className="small text-body-secondary ms-2">
                Neueste {alerts.items.length} von {alerts.total.toLocaleString("de-DE")}
              </span>
            )}
          </div>
          {updatedAt && (
            <span className="small text-body-secondary ms-auto">
              Stand {formatTime(updatedAt, "full", false)}
            </span>
          )}
        </div>
      </div>

      {error && (
        <div role="alert" className="alert alert-danger py-2">
          {error} {alerts && "Die Anzeige ist nicht aktuell."}
        </div>
      )}

      {!alerts ? (
        !error && <p className="text-body-secondary">Alarme werden geladen …</p>
      ) : alerts.items.length === 0 ? (
        <div className="alert alert-info mb-0">Es liegen keine Alarme vor.</div>
      ) : (
        <div className="card shadow-sm">
          <div className="table-responsive">
            <table className="table table-sm table-hover align-middle mb-0">
              <thead className="table-light">
                <tr>
                  <th scope="col">Status</th>
                  <th scope="col">Schweregrad</th>
                  {!systemFilter && <th scope="col">Anlage</th>}
                  <th scope="col">Regel</th>
                  <th scope="col">Meldung</th>
                  <th scope="col">Ausgelöst</th>
                  <th scope="col">Bestätigt / Aufgelöst</th>
                  <th scope="col" className="text-end">
                    Aktion
                  </th>
                </tr>
              </thead>
              <tbody>
                {alerts.items.map((alert) => {
                  const open = alert.id === openId;
                  const status = STATUS_META[alert.status];
                  const severity = SEVERITY_META[alert.severity];
                  const detailTime = alert.resolved_at
                    ? `Aufgelöst ${formatTime(alert.resolved_at, "full", false)}`
                    : alert.acknowledged_at
                      ? `Bestätigt ${formatTime(alert.acknowledged_at, "full", false)}`
                      : "–";
                  return (
                    <Fragment key={alert.id}>
                      <tr
                        style={{ cursor: "pointer" }}
                        className={open ? "table-active" : ""}
                        onClick={() => setOpenId(open ? "" : alert.id)}
                      >
                        <td className="text-nowrap">
                          <span aria-hidden="true" className="me-1 text-body-secondary">
                            {open ? "▾" : "▸"}
                          </span>
                          <span className={`badge ${status.badge}`}>{status.label}</span>
                        </td>
                        <td>
                          <span className={`badge ${severity.badge}`}>{severity.label}</span>
                        </td>
                        {!systemFilter && (
                          <td className="text-nowrap">
                            {systemLabels.get(alert.heating_system_id) ?? alert.heating_system_id}
                          </td>
                        )}
                        <td className="text-nowrap">{RULE_LABELS[alert.rule_code]}</td>
                        <td>{alert.message}</td>
                        <td className="text-nowrap">
                          {formatTime(alert.triggered_at, "full", false)}
                        </td>
                        <td className="text-nowrap small text-body-secondary">{detailTime}</td>
                        <td className="text-end text-nowrap">
                          {alert.status === "active" ? (
                            <button
                              type="button"
                              className="btn btn-outline-primary btn-sm"
                              disabled={busyId === alert.id}
                              onClick={(event) => {
                                event.stopPropagation();
                                void acknowledge(alert.id);
                              }}
                            >
                              {busyId === alert.id ? "…" : "Bestätigen"}
                            </button>
                          ) : (
                            <span className="text-body-secondary">–</span>
                          )}
                        </td>
                      </tr>
                      {open && (
                        <tr>
                          <td colSpan={columnCount} className="bg-body-tertiary p-3">
                            <AlertDetails
                              apiKey={apiKey}
                              alertId={alert.id}
                              systemLabels={systemLabels}
                              onUnauthorized={onUnauthorized}
                            />
                          </td>
                        </tr>
                      )}
                    </Fragment>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </section>
  );
}
