import { api, type AlertList, type Efficiency, type Gateway, type Interval, type Point } from "./api";

const MINUTE = 60_000;
const HOUR = 60 * MINUTE;
const DAY = 24 * HOUR;

interface Range {
  label: string;
  duration: number;
  interval: Interval;
  /** Gruppierung der Energiebalken; Rohwerte wären je Messung zu klein. */
  energyInterval: Exclude<Interval, "raw">;
  refresh: number;
}

export const RANGES = {
  "15m": { label: "15 Minuten", duration: 15 * MINUTE, interval: "raw", energyInterval: "5m", refresh: 10_000 },
  "1h": { label: "1 Stunde", duration: HOUR, interval: "raw", energyInterval: "5m", refresh: 10_000 },
  "24h": { label: "24 Stunden", duration: DAY, interval: "5m", energyInterval: "1h", refresh: MINUTE },
  "7d": { label: "7 Tage", duration: 7 * DAY, interval: "1h", energyInterval: "1d", refresh: MINUTE },
  "30d": { label: "30 Tage", duration: 30 * DAY, interval: "1h", energyInterval: "1d", refresh: MINUTE },
} satisfies Record<string, Range>;

export type RangeKey = keyof typeof RANGES;

const STEP: Record<Interval, number> = { raw: 5_000, "5m": 5 * MINUTE, "1h": HOUR, "1d": DAY };
/** Ältere Messwerte gelten nicht mehr als aktuell. */
const LATEST_MAX_AGE = 5 * MINUTE;

export interface Metrics {
  from: number;
  to: number;
  latest: Point | null;
  series: Point[];
  energy: Point[];
  efficiency: Efficiency;
  gateways: Gateway[];
  alerts: AlertList;
}

export async function loadMetrics(
  key: string,
  systemId: string,
  rangeKey: RangeKey,
  signal: AbortSignal,
): Promise<Metrics> {
  const range: Range = RANGES[rangeKey];
  const to = new Date();
  // Auf eine volle Gruppe abrunden, sonst wäre der erste Energiebalken unvollständig.
  const step = STEP[range.energyInterval];
  const from = new Date(Math.floor((to.getTime() - range.duration) / step) * step);
  const recent = new Date(to.getTime() - LATEST_MAX_AGE);

  const [series, energy, latest, efficiency, gateways, alerts] = await Promise.all([
    api.series(key, systemId, from, to, range.interval, signal),
    api.series(key, systemId, from, to, range.energyInterval, signal),
    api.series(key, systemId, recent, to, "raw", signal),
    api.efficiency(key, systemId, from, to, signal),
    api.gateways(key, systemId, signal),
    api.alerts(key, systemId, signal),
  ]);
  return {
    from: from.getTime(),
    to: to.getTime(),
    latest: latest.at(-1) ?? null,
    series,
    energy,
    efficiency,
    gateways,
    alerts,
  };
}

export interface ChartRow {
  time: number;
  flow: number | null;
  return: number | null;
  outdoor: number | null;
  pressure: number | null;
}

/** Fügt bei Datenlücken eine leere Zeile ein, damit die Linie dort unterbrochen ist. */
export function toChartRows(points: Point[], rangeKey: RangeKey): ChartRow[] {
  const { interval }: Range = RANGES[rangeKey];
  const maxGap = interval === "raw" ? MINUTE : 1.5 * STEP[interval];
  const rows: ChartRow[] = [];
  for (const point of points) {
    const time = Date.parse(point.bucket);
    const previous = rows.at(-1);
    if (previous && time - previous.time > maxGap) {
      rows.push({ time: previous.time + 1, flow: null, return: null, outdoor: null, pressure: null });
    }
    rows.push({
      time,
      flow: point.avg_flow_temp_c,
      return: point.avg_return_temp_c,
      outdoor: point.avg_outdoor_temp_c,
      pressure: point.avg_pressure_bar,
    });
  }
  return rows;
}

export function formatNumber(value: number | null | undefined, unit: string, digits = 1): string {
  if (value == null) return "–";
  const text = value.toLocaleString("de-DE", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
  return `${text} ${unit}`;
}

export function formatTime(time: number | string, style: "axis" | "full", days: boolean): string {
  const date = new Date(time);
  if (style === "full") {
    return date.toLocaleString("de-DE", { dateStyle: "short", timeStyle: days ? "short" : "medium" });
  }
  return days
    ? date.toLocaleDateString("de-DE", { day: "2-digit", month: "2-digit" })
    : date.toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" });
}
