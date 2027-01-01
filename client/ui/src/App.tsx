import { useCallback, useEffect, useState } from "react";
import {
  ApiError,
  api,
  type BackendMeta,
  type Entities,
  type Entity,
  type Kind,
  type Settings,
} from "./api";
import { DeleteDialog } from "./DeleteDialog";
import { EntityForm } from "./EntityForm";
import { EntityTable } from "./EntityTable";
import { Login } from "./Login";
import { MetaView } from "./MetaView";
import { KINDS } from "./model";

// sessionStorage: Der Schlüssel verschwindet mit dem Schließen des Tabs.
const STORAGE_KEY = "thermopilot-ui-key";

type Section = "meta" | "entities";
type OpenDialog = { type: "form"; entity: Entity | null } | { type: "delete"; entity: Entity };

export function App() {
  const [uiKey, setUiKey] = useState(() => sessionStorage.getItem(STORAGE_KEY) ?? "");
  const [section, setSection] = useState<Section>("meta");
  const [kind, setKind] = useState<Kind>("buildings");
  const [entities, setEntities] = useState<Entities | null>(null);
  const [meta, setMeta] = useState<BackendMeta | null>(null);
  const [metaLoading, setMetaLoading] = useState(false);
  const [metaError, setMetaError] = useState("");
  const [dialog, setDialog] = useState<OpenDialog | null>(null);
  const [error, setError] = useState("");

  const logout = useCallback((message = "") => {
    sessionStorage.removeItem(STORAGE_KEY);
    setUiKey("");
    setSection("meta");
    setEntities(null);
    setMeta(null);
    setMetaError("");
    setDialog(null);
    setError(message);
  }, []);

  const load = useCallback(
    async (key: string) => {
      try {
        setEntities(await api.loadAll(key));
        sessionStorage.setItem(STORAGE_KEY, key);
        setError("");
      } catch (reason) {
        if (reason instanceof ApiError && reason.status === 401) logout(reason.message);
        else setError(reason instanceof Error ? reason.message : String(reason));
      }
    },
    [logout],
  );

  const loadMeta = useCallback(
    async (key: string) => {
      setMetaLoading(true);
      setMetaError("");
      try {
        setMeta(await api.getBackendMeta(key));
      } catch (reason) {
        if (reason instanceof ApiError && reason.status === 401) logout(reason.message);
        else setMetaError(reason instanceof Error ? reason.message : String(reason));
      } finally {
        setMetaLoading(false);
      }
    },
    [logout],
  );

  useEffect(() => {
    if (!uiKey) return;
    void load(uiKey);
    void loadMeta(uiKey);
  }, [uiKey, load, loadMeta]);

  if (!uiKey) return <Login error={error} onLogin={setUiKey} />;

  async function finish(action: Promise<unknown>) {
    await action;
    setDialog(null);
    await load(uiKey);
  }

  const save = (entity: Entity | null) => (settings: Settings) =>
    finish(
      entity
        ? api.update(uiKey, kind, entity.name, settings)
        : api.create(uiKey, kind, settings),
    );

  return (
    <div className="mx-auto max-w-6xl p-4 sm:p-8">
      <header className="mb-4 flex items-center justify-between">
        <h1 className="text-xl font-semibold">ThermoPilot Client</h1>
        <div className="flex gap-2">
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => (section === "meta" ? void loadMeta(uiKey) : void load(uiKey))}
          >
            Aktualisieren
          </button>
          <button type="button" className="btn btn-secondary" onClick={() => logout()}>
            Abmelden
          </button>
        </div>
      </header>

      <nav
        aria-label="Hauptmenü"
        className="mb-6 flex items-center gap-2 border-b border-slate-200 pb-3"
      >
        <button
          type="button"
          aria-current={section === "meta" ? "page" : undefined}
          className={`btn ${section === "meta" ? "bg-teal-700 text-white" : "text-slate-700 hover:bg-slate-200"}`}
          onClick={() => {
            setSection("meta");
            void loadMeta(uiKey);
          }}
        >
          GET /api/v1/meta
        </button>
        <button
          type="button"
          aria-current={section === "entities" ? "page" : undefined}
          className={`btn ${section === "entities" ? "bg-teal-700 text-white" : "text-slate-700 hover:bg-slate-200"}`}
          onClick={() => setSection("entities")}
        >
          Entitäten
        </button>
      </nav>

      {error && (
        <p role="alert" className="mb-4 rounded-md bg-red-50 px-3 py-2 text-sm text-red-800">
          {error}
        </p>
      )}

      {section === "meta" && (
        <main>
          <MetaView
            meta={meta}
            loading={metaLoading}
            error={metaError}
            onReload={() => void loadMeta(uiKey)}
          />
        </main>
      )}

      {section === "entities" && entities && (
        <main>
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <nav aria-label="Entitäten" className="flex gap-1">
              {(Object.keys(KINDS) as Kind[]).map((item) => (
                <button
                  key={item}
                  type="button"
                  aria-current={item === kind ? "page" : undefined}
                  className={`btn ${item === kind ? "bg-slate-800 text-white" : "text-slate-600 hover:bg-slate-200"}`}
                  onClick={() => setKind(item)}
                >
                  {KINDS[item].title} ({entities[item].length})
                </button>
              ))}
            </nav>
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => setDialog({ type: "form", entity: null })}
            >
              {KINDS[kind].singular} anlegen
            </button>
          </div>
          <section className="rounded-xl bg-white shadow-sm ring-1 ring-slate-200">
            <EntityTable
              kind={kind}
              entities={entities}
              onEdit={(entity) => setDialog({ type: "form", entity })}
              onDelete={(entity) => setDialog({ type: "delete", entity })}
            />
          </section>
          <p className="mt-3 text-xs text-slate-500">
            Gebäude werden direkt mit dem Backend (<code>/api/v1/buildings</code>) synchronisiert;
            Heizungsanlagen und Gateways registriert der Client beim nächsten Start.
          </p>
        </main>
      )}

      {entities && dialog?.type === "form" && (
        <EntityForm
          kind={kind}
          entity={dialog.entity}
          entities={entities}
          onSave={save(dialog.entity)}
          onClose={() => setDialog(null)}
        />
      )}
      {dialog?.type === "delete" && (
        <DeleteDialog
          entity={dialog.entity}
          singular={KINDS[kind].singular}
          onDelete={() => finish(api.remove(uiKey, kind, dialog.entity.name))}
          onClose={() => setDialog(null)}
        />
      )}
    </div>
  );
}
