import { useCallback, useEffect, useState } from "react";
import { AlertsTable, type SystemOption } from "./AlertsTable";
import { ApiError, api } from "./api";
import { Dashboard } from "./Dashboard";
import { Login } from "./Login";
import { RANGES, type RangeKey } from "./metrics";
import { ObservabilityView } from "./ObservabilityView";

// sessionStorage: Der Schlüssel verschwindet mit dem Schließen des Tabs.
const STORAGE_KEY = "thermopilot-api-key";
const SYSTEMS_REFRESH = 60_000;

type TabKey = "metrics" | "alerts" | "observability";

export function App() {
  const [apiKey, setApiKey] = useState(() => sessionStorage.getItem(STORAGE_KEY) ?? "");
  const [systems, setSystems] = useState<SystemOption[] | null>(null);
  const [selected, setSelected] = useState("");
  const [range, setRange] = useState<RangeKey>("1h");
  const [tab, setTab] = useState<TabKey>("metrics");
  const [error, setError] = useState("");

  const logout = useCallback((message = "") => {
    sessionStorage.removeItem(STORAGE_KEY);
    setApiKey("");
    setSystems(null);
    setError(message);
  }, []);

  useEffect(() => {
    if (!apiKey) return;
    let active = true;

    // Regelmäßig, damit neue Anlagen und geänderte Sollwerte ohne Neuladen erscheinen.
    async function load() {
      try {
        const [buildings, items] = await Promise.all([api.buildings(apiKey), api.systems(apiKey)]);
        if (!active) return;
        const names = new Map(buildings.map((building) => [building.id, building.name]));
        setSystems(
          items
            .map((item) => ({ ...item, label: `${names.get(item.building_id) ?? "?"} – ${item.name}` }))
            .sort((a, b) => a.label.localeCompare(b.label, "de")),
        );
        sessionStorage.setItem(STORAGE_KEY, apiKey);
        setError("");
      } catch (reason) {
        if (!active) return;
        if (reason instanceof ApiError && reason.status === 401) logout(reason.message);
        else setError(reason instanceof Error ? reason.message : String(reason));
      }
    }

    void load();
    const timer = window.setInterval(load, SYSTEMS_REFRESH);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [apiKey, logout]);

  if (!apiKey) {
    return (
      <Login
        error={error}
        onLogin={(key) => {
          setError("");
          setApiKey(key);
        }}
      />
    );
  }

  const system = systems?.find((item) => item.id === selected) ?? systems?.[0];
  return (
    <>
      <nav className="navbar bg-dark mb-4" data-bs-theme="dark">
        <div className="container-xl">
          <div className="d-flex align-items-center gap-4">
            <span className="navbar-brand mb-0 h1">ThermoPilot Backend</span>
            <ul className="navbar-nav flex-row gap-2">
              <li className="nav-item">
                <button
                  type="button"
                  className={`nav-link btn btn-link px-2 py-1 ${tab === "metrics" ? "active fw-semibold text-white" : ""}`}
                  aria-current={tab === "metrics" ? "page" : undefined}
                  onClick={() => setTab("metrics")}
                >
                  Messwerte
                </button>
              </li>
              <li className="nav-item">
                <button
                  type="button"
                  className={`nav-link btn btn-link px-2 py-1 ${tab === "alerts" ? "active fw-semibold text-white" : ""}`}
                  aria-current={tab === "alerts" ? "page" : undefined}
                  onClick={() => setTab("alerts")}
                >
                  Alarme
                </button>
              </li>
              <li className="nav-item">
                <button
                  type="button"
                  className={`nav-link btn btn-link px-2 py-1 ${tab === "observability" ? "active fw-semibold text-white" : ""}`}
                  aria-current={tab === "observability" ? "page" : undefined}
                  onClick={() => setTab("observability")}
                >
                  Observability
                </button>
              </li>
            </ul>
          </div>
          <button type="button" className="btn btn-outline-light btn-sm" onClick={() => logout()}>
            Abmelden
          </button>
        </div>
      </nav>
      <main className="container-xl pb-4">
        {error && !system && tab !== "observability" && (
          <div role="alert" className="alert alert-danger">
            {error}
          </div>
        )}
        {tab === "observability" && <ObservabilityView />}
        {tab === "alerts" && systems && (
          <AlertsTable apiKey={apiKey} systems={systems} onUnauthorized={logout} />
        )}
        {tab === "metrics" && systems?.length === 0 && (
          <div className="alert alert-info">Es sind noch keine Heizungsanlagen registriert.</div>
        )}
        {tab === "metrics" && system && (
          <>
            <div className="row g-3 mb-3 align-items-end">
              <div className="col-md-6 col-lg-4">
                <label htmlFor="system" className="form-label">
                  Heizungsanlage
                </label>
                <select
                  id="system"
                  className="form-select"
                  value={system.id}
                  onChange={(event) => setSelected(event.target.value)}
                >
                  {systems?.map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.label}
                    </option>
                  ))}
                </select>
              </div>
              <div className="col-md-auto">
                <div className="btn-group flex-wrap" role="group" aria-label="Zeitraum">
                  {(Object.keys(RANGES) as RangeKey[]).map((item) => (
                    <button
                      key={item}
                      type="button"
                      aria-pressed={item === range}
                      className={`btn ${item === range ? "btn-primary" : "btn-outline-primary"}`}
                      onClick={() => setRange(item)}
                    >
                      {RANGES[item].label}
                    </button>
                  ))}
                </div>
              </div>
            </div>
            <Dashboard
              key={`${system.id}-${range}`}
              apiKey={apiKey}
              system={system}
              range={range}
              onUnauthorized={logout}
            />
          </>
        )}
      </main>
    </>
  );
}
