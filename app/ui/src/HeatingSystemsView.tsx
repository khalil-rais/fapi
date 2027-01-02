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

function SystemDetails({
  apiKey,
  systemId,
  buildingName,
  onUnauthorized,
}: Props & { systemId: string; buildingName: string }) {
  const [system, setSystem] = useState<HeatingSystem | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    api
      .system(apiKey, systemId, controller.signal)
      .then((result) => {
        if (!controller.signal.aborted) setSystem(result);
      })
      .catch((reason: unknown) => {
        if (controller.signal.aborted) return;
        if (reason instanceof ApiError && reason.status === 401) onUnauthorized(reason.message);
        else setError(reason instanceof Error ? reason.message : String(reason));
      });
    return () => controller.abort();
  }, [apiKey, systemId, onUnauthorized]);

  if (error) {
    return (
      <div role="alert" className="alert alert-danger mb-0">
        {error}
      </div>
    );
  }
  if (!system) return <p className="text-body-secondary mb-0">Eigenschaften werden geladen …</p>;

  return (
    <>
      <h3 className="h6 mb-3">Eigenschaften: {system.name}</h3>
      <dl className="row mb-0 small">
        <dt className="col-sm-3 text-body-secondary">ID</dt>
        <dd className="col-sm-9">
          <code>{system.id}</code>
        </dd>
        <dt className="col-sm-3 text-body-secondary">Gebäude</dt>
        <dd className="col-sm-9">
          {buildingName} <code className="ms-1 text-body-secondary">({system.building_id})</code>
        </dd>
        <dt className="col-sm-3 text-body-secondary">Typ</dt>
        <dd className="col-sm-9">{SYSTEM_TYPES[system.system_type]}</dd>
        <dt className="col-sm-3 text-body-secondary">Nennleistung</dt>
        <dd className="col-sm-9">{formatNumber(system.nominal_power_kw, "kW")}</dd>
        <dt className="col-sm-3 text-body-secondary">Standort</dt>
        <dd className="col-sm-9">{system.location ?? "–"}</dd>
        <dt className="col-sm-3 text-body-secondary">Vorlauf-Sollwert</dt>
        <dd className="col-sm-9">{formatNumber(system.target_flow_temp_c, "°C")}</dd>
        <dt className="col-sm-3 text-body-secondary">Status</dt>
        <dd className="col-sm-9">{system.is_archived ? "Archiviert" : "Aktiv"}</dd>
        <dt className="col-sm-3 text-body-secondary">Angelegt</dt>
        <dd className="col-sm-9">{formatTime(system.created_at, "full", false)}</dd>
        <dt className="col-sm-3 text-body-secondary">Geändert</dt>
        <dd className="col-sm-9 mb-0">{formatTime(system.updated_at, "full", false)}</dd>
      </dl>
    </>
  );
}

export function HeatingSystemsView({ apiKey, onUnauthorized }: Props) {
  const [openId, setOpenId] = useState("");
  const [systems, setSystems] = useState<HeatingSystem[] | null>(null);
  const [buildingNames, setBuildingNames] = useState<Map<string, string>>(new Map());
  const [error, setError] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    Promise.all([api.buildings(apiKey), api.systems(apiKey, controller.signal)])
      .then(([buildings, items]) => {
        if (controller.signal.aborted) return;
        setBuildingNames(new Map(buildings.map((building) => [building.id, building.name])));
        setSystems(items);
      })
      .catch((reason: unknown) => {
        if (controller.signal.aborted) return;
        if (reason instanceof ApiError && reason.status === 401) onUnauthorized(reason.message);
        else setError(reason instanceof Error ? reason.message : String(reason));
      });
    return () => controller.abort();
  }, [apiKey, onUnauthorized]);

  if (error) {
    return (
      <div role="alert" className="alert alert-danger">
        {error}
      </div>
    );
  }
  if (!systems) return <p className="text-body-secondary">Heizungssysteme werden geladen …</p>;
  if (systems.length === 0) {
    return <div className="alert alert-info">Es sind noch keine Heizungssysteme registriert.</div>;
  }

  return (
    <section>
      <h2 className="h5 mb-3">Heizungssysteme</h2>
      <div className="card shadow-sm">
        <div className="table-responsive">
          <table className="table table-hover align-middle mb-0">
            <thead className="table-light">
              <tr>
                <th scope="col">Name</th>
                <th scope="col">Gebäude</th>
                <th scope="col">Typ</th>
                <th scope="col">Nennleistung</th>
                <th scope="col">Vorlauf-Sollwert</th>
              </tr>
            </thead>
            <tbody>
              {systems.map((system) => {
                const open = system.id === openId;
                const buildingName = buildingNames.get(system.building_id) ?? "–";
                return (
                  <Fragment key={system.id}>
                    <tr
                      style={{ cursor: "pointer" }}
                      className={open ? "table-active" : ""}
                      onClick={() => setOpenId(open ? "" : system.id)}
                    >
                      <td>
                        <button
                          type="button"
                          className="btn btn-link p-0 text-start text-decoration-none"
                          aria-expanded={open}
                        >
                          <span aria-hidden="true">{open ? "▾" : "▸"}</span> {system.name}
                        </button>
                      </td>
                      <td>{buildingName}</td>
                      <td>{SYSTEM_TYPES[system.system_type]}</td>
                      <td>{formatNumber(system.nominal_power_kw, "kW")}</td>
                      <td>{formatNumber(system.target_flow_temp_c, "°C")}</td>
                    </tr>
                    {open && (
                      <tr>
                        <td colSpan={5} className="bg-body-tertiary p-3">
                          <SystemDetails
                            apiKey={apiKey}
                            systemId={system.id}
                            buildingName={buildingName}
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
