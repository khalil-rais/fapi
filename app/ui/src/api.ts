export type Interval = "raw" | "5m" | "1h" | "1d";

export interface Building {
  id: string;
  name: string;
  address: string;
  city: string;
  postal_code: string;
  created_at: string;
  updated_at: string;
}

export interface HeatingSystem {
  id: string;
  building_id: string;
  name: string;
  system_type: "gas" | "heat_pump" | "district_heating" | "hybrid";
  nominal_power_kw: number;
  location: string | null;
  target_flow_temp_c: number | null;
  is_archived: boolean;
  created_at: string;
  updated_at: string;
}

export interface Gateway {
  id: string;
  heating_system_id: string;
  serial_number: string;
  status: "online" | "offline";
  firmware_version: string;
  last_seen_at: string | null;
  is_archived: boolean;
  created_at: string;
  updated_at: string;
}

export interface Point {
  bucket: string;
  avg_flow_temp_c: number;
  avg_return_temp_c: number;
  avg_outdoor_temp_c: number;
  avg_pressure_bar: number;
  total_energy_kwh: number;
  active_ratio: number;
}

export interface Efficiency {
  sample_count: number;
  avg_delta_t_c: number | null;
  runtime_hours: number;
  total_energy_kwh: number;
  estimated_co2_kg: number;
}

export interface Alert {
  id: string;
  heating_system_id: string;
  gateway_id: string | null;
  rule_code: "low_pressure" | "flow_temp_below_target" | "gateway_timeout";
  severity: "warning" | "critical";
  status: "active" | "acknowledged" | "resolved";
  message: string;
  triggered_at: string;
  acknowledged_at: string | null;
  resolved_at: string | null;
}

export interface AlertList {
  items: Alert[];
  total: number;
}

export interface HealthPayload {
  status: string;
}

export interface ReadinessPayload {
  status: "ready" | "not_ready";
  checks: {
    database: "ok" | "unavailable";
    mqtt: "ok" | "unavailable";
  };
}

export interface ProbeResponse<T> {
  httpStatus: number;
  data: T | null;
}

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

type Params = Record<string, string | number | boolean>;

async function request<T>(
  method: "GET" | "POST",
  key: string,
  path: string,
  params: Params = {},
  signal?: AbortSignal,
) {
  const query = new URLSearchParams(Object.entries(params).map(([k, v]) => [k, String(v)]));
  const url = query.size > 0 ? `/api/v1/${path}?${query}` : `/api/v1/${path}`;
  let response: Response;
  try {
    response = await fetch(url, { method, headers: { "X-API-Key": key }, signal });
  } catch (reason) {
    if (signal?.aborted) throw reason;
    throw new ApiError(0, "Das Backend ist nicht erreichbar.");
  }
  if (!response.ok) {
    const detail = (await response.json().catch(() => null))?.detail;
    throw new ApiError(
      response.status,
      typeof detail === "string" ? detail : `Unerwarteter Fehler (HTTP ${response.status}).`,
    );
  }
  return (await response.json()) as T;
}

function get<T>(key: string, path: string, params: Params = {}, signal?: AbortSignal) {
  return request<T>("GET", key, path, params, signal);
}

/** Liest alle Seiten einer Liste; die API liefert höchstens 100 Einträge je Anfrage. */
async function getAll<T>(key: string, path: string, params: Params, signal?: AbortSignal) {
  const items: T[] = [];
  for (;;) {
    const page = await get<{ items: T[]; total: number }>(
      key,
      path,
      { ...params, limit: 100, offset: items.length },
      signal,
    );
    items.push(...page.items);
    if (page.items.length === 0 || items.length >= page.total) return items;
  }
}

const ACTIVE = { is_archived: false };

export const api = {
  buildings: (key: string) => getAll<Building>(key, "buildings", {}),
  activeBuildings: (key: string, signal: AbortSignal) =>
    getAll<Building>(key, "buildings", ACTIVE, signal),
  building: (key: string, buildingId: string, signal: AbortSignal) =>
    get<Building>(key, `buildings/${buildingId}`, {}, signal),
  buildingSystems: (key: string, buildingId: string, signal: AbortSignal) =>
    getAll<HeatingSystem>(key, "heating-systems", { ...ACTIVE, building_id: buildingId }, signal),
  systems: (key: string, signal?: AbortSignal) =>
    getAll<HeatingSystem>(key, "heating-systems", ACTIVE, signal),
  system: (key: string, systemId: string, signal: AbortSignal) =>
    get<HeatingSystem>(key, `heating-systems/${systemId}`, {}, signal),
  gateways: (key: string, systemId: string, signal: AbortSignal) =>
    getAll<Gateway>(key, "gateways", { ...ACTIVE, heating_system_id: systemId }, signal),
  activeGateways: (key: string, signal: AbortSignal) =>
    getAll<Gateway>(key, "gateways", ACTIVE, signal),
  gateway: (key: string, gatewayId: string, signal: AbortSignal) =>
    get<Gateway>(key, `gateways/${gatewayId}`, {}, signal),
  async series(
    key: string,
    systemId: string,
    from: Date,
    to: Date,
    interval: Interval,
    signal: AbortSignal,
  ) {
    const params = { from: from.toISOString(), to: to.toISOString(), interval };
    const path = `heating-systems/${systemId}/telemetry`;
    return (await get<{ points: Point[] }>(key, path, params, signal)).points;
  },
  efficiency: (key: string, systemId: string, from: Date, to: Date, signal: AbortSignal) =>
    get<Efficiency>(
      key,
      `heating-systems/${systemId}/efficiency`,
      { from: from.toISOString(), to: to.toISOString() },
      signal,
    ),
  alerts: (key: string, systemId: string | undefined, signal: AbortSignal) =>
    get<AlertList>(
      key,
      "alerts",
      systemId ? { heating_system_id: systemId, limit: 100, offset: 0 } : { limit: 100, offset: 0 },
      signal,
    ),
  alert: (key: string, alertId: string, signal: AbortSignal) =>
    get<Alert>(key, `alerts/${alertId}`, {}, signal),
  acknowledgeAlert: (key: string, alertId: string) =>
    request<Alert>("POST", key, `alerts/${alertId}/acknowledge`),
  async health(signal?: AbortSignal): Promise<ProbeResponse<HealthPayload>> {
    const response = await fetch("/health", { signal });
    const data = (await response.json().catch(() => null)) as HealthPayload | null;
    return { httpStatus: response.status, data };
  },
  async ready(signal?: AbortSignal): Promise<ProbeResponse<ReadinessPayload>> {
    const response = await fetch("/ready", { signal });
    const data = (await response.json().catch(() => null)) as ReadinessPayload | null;
    return { httpStatus: response.status, data };
  },
};
