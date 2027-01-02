import { Fragment, useEffect, useState } from "react";
import { ApiError, api, type HeatingSystem } from "./api";
import { formatNumber, formatTime } from "./metrics";

interface Props {
  apiKey: string;
  onUnauthorized: (message: string) => void;
}

const SYSTEM_TYPES: Record<HeatingSystem["system_type"], string> = {
  gas: "Gas",
  heat_pump: "Wärmepumpe",
  district_heating: "Fernwärme",
  hybrid: "Hybrid",
};

/** Lädt einmal beim Einhängen; `load` darf sich danach nicht ändern. */
function useLoad<T>(load: (signal: AbortSignal) => Promise<T>, onUnauthorized: Props["onUnauthorized"]) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    load(controller.signal)
      .then((result) => {
        if (!controller.signal.aborted) setData(result);
      })
      .catch((reason: unknown) => {
        if (controller.signal.aborted) return;
        if (reason instanceof ApiError && reason.status === 401) onUnauthorized(reason.message);
        else setError(reason instanceof Error ? reason.message : String(reason));
      });
    return () => controller.abort();
  }, []);

  return { data, error };
}

function BuildingDetails({ apiKey, buildingId, onUnauthorized }: Props & { buildingId: string }) {
  // Der Einzelabruf enthält keine Anlagen, daher zusätzlich die gefilterte Anlagenliste.
  const { data, error } = useLoad(
    (signal) =>
      Promise.all([
        api.building(apiKey, buildingId, signal),
        api.buildingSystems(apiKey, buildingId, signal),
      ]),
    onUnauthorized,
  );

  if (error) {
    return (
      <div role="alert" className="alert alert-danger mb-0">
        {error}
      </div>
    );
  }
  if (!data) return <p className="text-body-secondary mb-0">Heizungsanlagen werden geladen …</p>;

  const [building, systems] = data;
  return (
    <>
      <h3 className="h6">Heizungsanlagen: {building.name}</h3>
      <p className="small text-body-secondary">
        {building.address}, {building.postal_code} {building.city} · angelegt{" "}
        {formatTime(building.created_at, "full", true)} · geändert{" "}
        {formatTime(building.updated_at, "full", true)}
      </p>
      {systems.length === 0 ? (
        <div className="alert alert-info mb-0">Diesem Gebäude sind keine Heizungsanlagen zugeordnet.</div>
      ) : (
        <div className="table-responsive">
          <table className="table table-sm mb-0">
            <thead>
              <tr>
                <th scope="col">Name</th>
                <th scope="col">Typ</th>
                <th scope="col">Nennleistung</th>
                <th scope="col">Standort</th>
                <th scope="col">Vorlauf-Sollwert</th>
              </tr>
            </thead>
            <tbody>
              {systems.map((system) => (
                <tr key={system.id}>
                  <td>{system.name}</td>
                  <td>{SYSTEM_TYPES[system.system_type]}</td>
                  <td>{formatNumber(system.nominal_power_kw, "kW")}</td>
                  <td>{system.location ?? "–"}</td>
                  <td>{formatNumber(system.target_flow_temp_c, "°C")}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}

export function BuildingsView({ apiKey, onUnauthorized }: Props) {
  const [openId, setOpenId] = useState("");
  const { data: buildings, error } = useLoad(
    (signal) => api.activeBuildings(apiKey, signal),
    onUnauthorized,
  );

  if (error) {
    return (
      <div role="alert" className="alert alert-danger">
        {error}
      </div>
    );
  }
  if (!buildings) return <p className="text-body-secondary">Gebäude werden geladen …</p>;
  if (buildings.length === 0) {
    return <div className="alert alert-info">Es sind noch keine Gebäude registriert.</div>;
  }

  return (
    <section>
      <h2 className="h5 mb-3">Gebäude</h2>
      <div className="card shadow-sm">
        <div className="table-responsive">
          <table className="table table-hover align-middle mb-0">
            <thead className="table-light">
              <tr>
                <th scope="col">Name</th>
                <th scope="col">Adresse</th>
                <th scope="col">PLZ</th>
                <th scope="col">Ort</th>
              </tr>
            </thead>
            <tbody>
              {buildings.map((building) => {
                const open = building.id === openId;
                return (
                  <Fragment key={building.id}>
                    <tr
                      style={{ cursor: "pointer" }}
                      className={open ? "table-active" : ""}
                      onClick={() => setOpenId(open ? "" : building.id)}
                    >
                      <td>
                        {/* Für die Tastatur; der Klick wirkt über die Zeile. */}
                        <button
                          type="button"
                          className="btn btn-link p-0 text-start text-decoration-none"
                          aria-expanded={open}
                        >
                          <span aria-hidden="true">{open ? "▾" : "▸"}</span> {building.name}
                        </button>
                      </td>
                      <td>{building.address}</td>
                      <td>{building.postal_code}</td>
                      <td>{building.city}</td>
                    </tr>
                    {open && (
                      <tr>
                        <td colSpan={4} className="bg-body-tertiary p-3">
                          <BuildingDetails
                            apiKey={apiKey}
                            buildingId={building.id}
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
    </section>
  );
}
