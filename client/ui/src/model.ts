import type { Entities, Entity, Kind, Settings } from "./api";

export interface Field {
  /** Punkte stehen für verschachtelte Einstellungen, z. B. `night_setback.enabled`. */
  key: string;
  label: string;
  type: "text" | "number" | "time" | "checkbox" | "select";
  required?: boolean;
  /** Nach der Registrierung am Backend nicht mehr änderbar. */
  fixed?: boolean;
  min?: number;
  max?: number;
  options?: { value: string; label: string }[];
  /** Auswahl aus den vorhandenen Entitäten dieser Art. */
  reference?: Kind;
  /** Feld nur anzeigen, wenn diese Checkbox aktiv ist. */
  visibleIf?: string;
}

export const SYSTEM_TYPES: Record<string, string> = {
  gas: "Gas",
  heat_pump: "Wärmepumpe",
  district_heating: "Fernwärme",
  hybrid: "Hybrid",
};

const SETBACK = "night_setback.enabled";

export const KINDS: Record<Kind, { title: string; singular: string; fields: Field[] }> = {
  buildings: {
    title: "Gebäude",
    singular: "Gebäude",
    fields: [
      { key: "name", label: "Name", type: "text", required: true, max: 200 },
      { key: "address", label: "Adresse", type: "text", required: true, max: 300 },
      { key: "postal_code", label: "PLZ", type: "text", required: true, max: 20 },
      { key: "city", label: "Ort", type: "text", required: true, max: 120 },
    ],
  },
  "heating-systems": {
    title: "Heizungsanlagen",
    singular: "Heizungsanlage",
    fields: [
      { key: "name", label: "Name", type: "text", required: true, max: 200 },
      {
        key: "building",
        label: "Gebäude",
        type: "select",
        required: true,
        fixed: true,
        reference: "buildings",
      },
      {
        key: "system_type",
        label: "Anlagentyp",
        type: "select",
        required: true,
        options: Object.entries(SYSTEM_TYPES).map(([value, label]) => ({ value, label })),
      },
      { key: "nominal_power_kw", label: "Nennleistung (kW)", type: "number", required: true, min: 0 },
      { key: "location", label: "Standort", type: "text", max: 200 },
      { key: "target_flow_temp_c", label: "Vorlauf-Sollwert (°C)", type: "number", min: 20, max: 120 },
      { key: SETBACK, label: "Nachtabsenkung aktiv", type: "checkbox" },
      { key: "night_setback.start_time", label: "Beginn", type: "time", required: true, visibleIf: SETBACK },
      { key: "night_setback.end_time", label: "Ende", type: "time", required: true, visibleIf: SETBACK },
      {
        key: "night_setback.reduction_k",
        label: "Absenkung (K)",
        type: "number",
        required: true,
        min: 0,
        max: 30,
        visibleIf: SETBACK,
      },
    ],
  },
  gateways: {
    title: "Gateways",
    singular: "Gateway",
    fields: [
      { key: "serial_number", label: "Seriennummer", type: "text", required: true, fixed: true, max: 100 },
      {
        key: "heating_system",
        label: "Heizungsanlage",
        type: "select",
        required: true,
        fixed: true,
        reference: "heating-systems",
      },
      { key: "firmware_version", label: "Firmware", type: "text", required: true, max: 50 },
    ],
  },
};

export type FormValues = Record<string, string | boolean>;

export function displayName(entity: Entity): string {
  return String(entity.settings?.name ?? entity.settings?.serial_number ?? entity.name);
}

export function referenceLabel(entities: Entities, kind: Kind, name: unknown): string {
  const target = entities[kind].find((entity) => entity.name === name);
  return target ? displayName(target) : `${String(name)} (fehlt)`;
}

export function toFormValues(fields: Field[], settings: Settings | null): FormValues {
  return Object.fromEntries(
    fields.map(({ key, type }) => {
      const value = key
        .split(".")
        .reduce<unknown>((node, part) => (node as Settings | null | undefined)?.[part], settings);
      return [key, type === "checkbox" ? value === true : value == null ? "" : String(value)];
    }),
  );
}

export function toSettings(fields: Field[], values: FormValues): Settings {
  const settings: Settings = {};
  for (const { key, type, visibleIf } of fields) {
    if (visibleIf && !values[visibleIf]) continue;
    const raw = values[key];
    const value =
      typeof raw === "boolean" ? raw : !raw?.trim() ? null : type === "number" ? Number(raw) : raw.trim();
    const [group, child] = key.split(".") as [string, string | undefined];
    if (child === undefined) settings[group] = value;
    else settings[group] = { ...(settings[group] as Settings | undefined), [child]: value };
  }
  return settings;
}

/** Nur geänderte Werte: So überschreibt die UI keinen Sollwert, den ein Befehl inzwischen setzte. */
export function changedSettings(fields: Field[], before: Settings, values: FormValues): Settings {
  const original = toSettings(fields, toFormValues(fields, before));
  return Object.fromEntries(
    Object.entries(toSettings(fields, values)).filter(
      ([key, value]) => JSON.stringify(value) !== JSON.stringify(original[key]),
    ),
  );
}
