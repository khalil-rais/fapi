export type Kind = "buildings" | "heating-systems" | "gateways";
export type Settings = Record<string, unknown>;

export interface Entity {
  name: string;
  settings: Settings | null;
  backend_id: string | null;
  last_sync_at: string | null;
  last_error: string | null;
  file_error: string | null;
}

export type Entities = Record<Kind, Entity[]>;

export interface BackendMeta {
  service: string;
  api_version: string;
  [key: string]: unknown;
}

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
    readonly fields: Record<string, string> = {},
  ) {
    super(message);
  }
}

async function request<T>(key: string, method: string, path: string, body?: Settings): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api/ui/${path}`, {
      method,
      // Header erlauben nur Latin-1; andere Zeichen kann ein gültiger Schlüssel nicht enthalten.
      headers: { "X-UI-Key": key, "Content-Type": "application/json" },
      body: body && JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, "Der Client ist nicht erreichbar.");
  }
  if (!response.ok) {
    const detail = (await response.json().catch(() => null))?.detail;
    throw new ApiError(
      response.status,
      detail?.message ?? `Unerwarteter Fehler (HTTP ${response.status}).`,
      detail?.fields,
    );
  }
  return response.status === 204 ? (undefined as T) : response.json();
}

const path = (kind: Kind, name: string) => `${kind}/${encodeURIComponent(name)}`;

export const api = {
  async loadAll(key: string): Promise<Entities> {
    const [buildings, systems, gateways] = await Promise.all([
      request<Entity[]>(key, "GET", "buildings"),
      request<Entity[]>(key, "GET", "heating-systems"),
      request<Entity[]>(key, "GET", "gateways"),
    ]);
    return { buildings, "heating-systems": systems, gateways };
  },
  create: (key: string, kind: Kind, settings: Settings) =>
    request<Entity>(key, "POST", kind, settings),
  update: (key: string, kind: Kind, name: string, changes: Settings) =>
    request<Entity>(key, "PATCH", path(kind, name), changes),
  remove: (key: string, kind: Kind, name: string) =>
    request<void>(key, "DELETE", path(kind, name)),
  getBackendMeta: (key: string) => request<BackendMeta>(key, "GET", "backend/meta"),
};
