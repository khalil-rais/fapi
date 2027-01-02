import type { BackendMeta } from "./api";

interface Props {
  meta: BackendMeta | null;
  loading: boolean;
  error: string;
  onReload: () => void;
}

export function MetaView({ meta, loading, error, onReload }: Props) {
  return (
    <section className="rounded-xl bg-white p-6 shadow-sm ring-1 ring-slate-200">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold text-slate-900">API-Metadaten</h2>
          <p className="text-xs text-slate-500">
            Anfrage: <code className="rounded bg-slate-100 px-1.5 py-0.5">GET /api/v1/meta</code>
          </p>
        </div>
        <button
          type="button"
          className="btn btn-primary"
          disabled={loading}
          onClick={onReload}
        >
          {loading ? "Lädt …" : "Erneut abfragen"}
        </button>
      </div>

      {error && (
        <p role="alert" className="mb-4 rounded-md bg-red-50 px-3 py-2 text-sm text-red-800">
          {error}
        </p>
      )}

      {loading && !meta && <p className="text-sm text-slate-500">Anfrage wird gesendet …</p>}

      {meta && (
        <div className="space-y-4">
          <dl className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div className="rounded-lg bg-slate-50 p-3 ring-1 ring-slate-200">
              <dt className="text-xs font-medium text-slate-500">Dienst (service)</dt>
              <dd className="mt-1 text-sm font-semibold text-slate-900">{meta.service}</dd>
            </div>
            <div className="rounded-lg bg-slate-50 p-3 ring-1 ring-slate-200">
              <dt className="text-xs font-medium text-slate-500">API-Version (api_version)</dt>
              <dd className="mt-1 text-sm font-semibold text-slate-900">{meta.api_version}</dd>
            </div>
          </dl>
          <div>
            <p className="mb-1 text-xs font-medium text-slate-500">JSON-Antwort</p>
            <pre className="overflow-x-auto rounded-lg bg-slate-900 p-4 text-xs text-slate-100">
              {JSON.stringify(meta, null, 2)}
            </pre>
          </div>
        </div>
      )}
    </section>
  );
}
