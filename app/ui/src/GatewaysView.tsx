import { Fragment, useCallback, useEffect, useState } from "react";
import { ApiError, api, type Gateway } from "./api";
import { formatTime } from "./metrics";

const REFRESH_MS = 10_000;

interface Props {
  apiKey: string;
  onUnauthorized: (message: string) => void;
}

/** Lädt regelmäßig neu, da sich Status und letzter Kontakt laufend ändern. */
function usePolling<T>(
  load: (signal: AbortSignal) => Promise<T>,
  onUnauthorized: Props["onUnauthorized"],
) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    let timer: number | undefined;

    async function refresh() {
      try {
        const result = await load(controller.signal);
        if (controller.signal.aborted) return;
        setData(result);
        setError("");
      } catch (reason) {
        if (controller.signal.aborted) return;
        if (reason instanceof ApiError && reason.status === 401) {
          onUnauthorized(reason.message);
          return;
        }
        setError(reason instanceof Error ? reason.message : String(reason));
      }
      timer = window.setTimeout(refresh, REFRESH_MS);
    }

    void refresh();
    return () => {
      controller.abort();
      window.clearTimeout(timer);
    };
  }, [load, onUnauthorized]);

  return { data, error };
}

function ErrorAlert({ error, stale }: { error: string; stale: boolean }) {
  return (
    <div role="alert" className="alert alert-danger">
      {error} {stale && "Die Anzeige ist nicht aktuell."}
    </div>
  );
}

function StatusBadge({ status }: { status: Gateway["status"] }) {
  const online = status === "online";
  return (
    <span className={`badge ${online ? "text-bg-success" : "text-bg-secondary"}`}>
      {online ? "Online" : "Offline"}
    </span>
  );
}

function formatLastSeen(gateway: Gateway) {
  return gateway.last_seen_at
    ? formatTime(gateway.last_seen_at, "full", false)
    : "Noch keine Daten";
}

function GatewayDetails({
  apiKey,
  gatewayId,
  systemNames,
  onUnauthorized,
}: Props & { gatewayId: string; systemNames: Map<string, string> }) {
  const load = useCallback(
    (signal: AbortSignal) => api.gateway(apiKey, gatewayId, signal),
    [apiKey, gatewayId],
  );
  const { data: gateway, error } = usePolling(load, onUnauthorized);

  if (!gateway) {
    return error ? (
      <ErrorAlert error={error} stale={false} />
    ) : (
      <p className="text-body-secondary mb-0">Eigenschaften werden geladen …</p>
    );
  }

  const properties = [
    { label: "ID", value: <code>{gateway.id}</code> },
    { label: "Seriennummer", value: gateway.serial_number },
    {
      label: "Heizungssystem",
      value: (
        <>
          {systemNames.get(gateway.heating_system_id) ?? "–"}{" "}
          <code className="text-body-secondary">({gateway.heating_system_id})</code>
        </>
      ),
    },
    { label: "Verbindung", value: <StatusBadge status={gateway.status} /> },
    { label: "Firmware", value: gateway.firmware_version },
    { label: "Letzter Kontakt", value: formatLastSeen(gateway) },
    { label: "Status", value: gateway.is_archived ? "Archiviert" : "Aktiv" },
    { label: "Angelegt", value: formatTime(gateway.created_at, "full", false) },
    { label: "Geändert", value: formatTime(gateway.updated_at, "full", false) },
  ];
  return (
    <>
      {error && <ErrorAlert error={error} stale />}
      <h3 className="h6 mb-3">Eigenschaften: {gateway.serial_number}</h3>
      <dl className="row mb-0 small">
        {properties.map(({ label, value }) => (
          <Fragment key={label}>
            <dt className="col-sm-3 text-body-secondary">{label}</dt>
            <dd className="col-sm-9">{value}</dd>
          </Fragment>
        ))}
      </dl>
    </>
  );
}

export function GatewaysView({ apiKey, onUnauthorized }: Props) {
  const [openId, setOpenId] = useState("");
  const load = useCallback(
    async (signal: AbortSignal) => {
      const [gateways, systems, buildings] = await Promise.all([
        api.activeGateways(apiKey, signal),
        api.systems(apiKey, signal),
        api.buildings(apiKey),
      ]);
      const buildingNames = new Map(buildings.map((item) => [item.id, item.name]));
      const systemNames = new Map(
        systems.map((item) => [
          item.id,
          `${buildingNames.get(item.building_id) ?? "?"} – ${item.name}`,
        ]),
      );
      return { gateways, systemNames };
    },
    [apiKey],
  );
  const { data, error } = usePolling(load, onUnauthorized);

  if (!data) {
    return error ? (
      <ErrorAlert error={error} stale={false} />
    ) : (
      <p className="text-body-secondary">Gateways werden geladen …</p>
    );
  }

  const { gateways, systemNames } = data;
  return (
    <section>
      <h2 className="h5 mb-3">Gateways</h2>
      {error && <ErrorAlert error={error} stale />}
      {gateways.length === 0 ? (
        <div className="alert alert-info">Es sind noch keine Gateways registriert.</div>
      ) : (
        <div className="card shadow-sm">
          <div className="table-responsive">
            <table className="table table-hover align-middle mb-0">
              <thead className="table-light">
                <tr>
                  <th scope="col">Seriennummer</th>
                  <th scope="col">Heizungssystem</th>
                  <th scope="col">Verbindung</th>
                  <th scope="col">Firmware</th>
                  <th scope="col">Letzter Kontakt</th>
                </tr>
              </thead>
              <tbody>
                {gateways.map((gateway) => {
                  const open = gateway.id === openId;
                  return (
                    <Fragment key={gateway.id}>
                      <tr
                        style={{ cursor: "pointer" }}
                        className={open ? "table-active" : ""}
                        onClick={() => setOpenId(open ? "" : gateway.id)}
                      >
                        <td>
                          {/* Für die Tastatur; der Klick wirkt über die Zeile. */}
                          <button
                            type="button"
                            className="btn btn-link p-0 text-start text-decoration-none"
                            aria-expanded={open}
                          >
                            <span aria-hidden="true">{open ? "▾" : "▸"}</span>{" "}
                            {gateway.serial_number}
                          </button>
                        </td>
                        <td>{systemNames.get(gateway.heating_system_id) ?? "–"}</td>
                        <td>
                          <StatusBadge status={gateway.status} />
                        </td>
                        <td>{gateway.firmware_version}</td>
                        <td>{formatLastSeen(gateway)}</td>
                      </tr>
                      {open && (
                        <tr>
                          <td colSpan={5} className="bg-body-tertiary p-3">
                            <GatewayDetails
                              apiKey={apiKey}
                              gatewayId={gateway.id}
                              systemNames={systemNames}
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
