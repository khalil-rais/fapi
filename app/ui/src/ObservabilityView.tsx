import { useCallback, useEffect, useState } from "react";
import { api, type HealthPayload, type ProbeResponse, type ReadinessPayload } from "./api";
import { formatTime } from "./metrics";

const REFRESH_MS = 10_000;

interface ProbeState {
  health: ProbeResponse<HealthPayload>;
  ready: ProbeResponse<ReadinessPayload>;
  checkedAt: number;
}

function StatusBadge({ ok, label }: { ok: boolean; label: string }) {
  return <span className={`badge ${ok ? "text-bg-success" : "text-bg-danger"}`}>{label}</span>;
}

export function ObservabilityView() {
  const [state, setState] = useState<ProbeState | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const check = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    try {
      const [health, ready] = await Promise.all([api.health(signal), api.ready(signal)]);
      setState({ health, ready, checkedAt: Date.now() });
      setError("");
    } catch (reason) {
      if (signal?.aborted) return;
      setError(reason instanceof Error ? reason.message : "Das Backend ist nicht erreichbar.");
    } finally {
      if (!signal?.aborted) setLoading(false);
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    let timer: number | undefined;

    async function loop() {
      await check(controller.signal);
      if (!controller.signal.aborted) timer = window.setTimeout(loop, REFRESH_MS);
    }

    void loop();
    return () => {
      controller.abort();
      window.clearTimeout(timer);
    };
  }, [check]);

  const healthOk = state?.health.httpStatus === 200 && state.health.data?.status === "ok";
  const readyOk = state?.ready.httpStatus === 200 && state.ready.data?.status === "ready";

  return (
    <section>
      <div className="d-flex flex-wrap align-items-center justify-content-between gap-2 mb-3">
        <h2 className="h5 mb-0">Observability</h2>
        <div className="d-flex align-items-center gap-3">
          {state && (
            <span className="small text-body-secondary">
              Stand {formatTime(state.checkedAt, "full", false)}
            </span>
          )}
          <button
            type="button"
            className="btn btn-outline-primary btn-sm"
            disabled={loading}
            onClick={() => void check()}
          >
            {loading ? "Prüfe …" : "Jetzt prüfen"}
          </button>
        </div>
      </div>

      {error && (
        <div role="alert" className="alert alert-danger">
          {error}
        </div>
      )}

      {!state ? (
        !error && <p className="text-body-secondary">Status wird geladen …</p>
      ) : (
        <div className="row g-3">
          <div className="col-md-6">
            <div className="card shadow-sm h-100">
              <div className="card-body">
                <div className="d-flex align-items-center justify-content-between mb-2">
                  <h3 className="h6 mb-0">
                    Liveness <code>GET /health</code>
                  </h3>
                  <StatusBadge
                    ok={healthOk}
                    label={`${state.health.httpStatus} ${state.health.data?.status ?? "Fehler"}`}
                  />
                </div>
                <p className="small text-body-secondary mb-3">
                  Prüft, ob der API-Prozess grundsätzlich antwortet.
                </p>
                <pre className="bg-body-tertiary border rounded p-2 mb-0 small">
                  {JSON.stringify(state.health.data, null, 2)}
                </pre>
              </div>
            </div>
          </div>

          <div className="col-md-6">
            <div className="card shadow-sm h-100">
              <div className="card-body">
                <div className="d-flex align-items-center justify-content-between mb-2">
                  <h3 className="h6 mb-0">
                    Readiness <code>GET /ready</code>
                  </h3>
                  <StatusBadge
                    ok={readyOk}
                    label={`${state.ready.httpStatus} ${state.ready.data?.status ?? "Fehler"}`}
                  />
                </div>
                <p className="small text-body-secondary mb-3">
                  Prüft die Erreichbarkeit von Datenbank und MQTT-Broker.
                </p>
                {state.ready.data?.checks && (
                  <div className="d-flex flex-wrap gap-3 mb-3 small">
                    <span>
                      Datenbank:{" "}
                      <StatusBadge
                        ok={state.ready.data.checks.database === "ok"}
                        label={state.ready.data.checks.database}
                      />
                    </span>
                    <span>
                      MQTT-Broker:{" "}
                      <StatusBadge
                        ok={state.ready.data.checks.mqtt === "ok"}
                        label={state.ready.data.checks.mqtt}
                      />
                    </span>
                  </div>
                )}
                <pre className="bg-body-tertiary border rounded p-2 mb-0 small">
                  {JSON.stringify(state.ready.data, null, 2)}
                </pre>
              </div>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
