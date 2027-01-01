import type { Entities, Entity, Kind } from "./api";
import { displayName, referenceLabel, SYSTEM_TYPES } from "./model";

interface Props {
  kind: Kind;
  entities: Entities;
  onEdit: (entity: Entity) => void;
  onDelete: (entity: Entity) => void;
}

type Column = [title: string, cell: (settings: Record<string, any>, entities: Entities) => string];

const decimal = (value: number) => value.toLocaleString("de-DE");

const COLUMNS: Record<Kind, Column[]> = {
  buildings: [
    ["Adresse", (s) => s.address],
    ["Ort", (s) => `${s.postal_code} ${s.city}`],
  ],
  "heating-systems": [
    ["Gebäude", (s, all) => referenceLabel(all, "buildings", s.building)],
    ["Typ", (s) => SYSTEM_TYPES[s.system_type] ?? s.system_type],
    ["Leistung", (s) => `${decimal(s.nominal_power_kw)} kW`],
    ["Sollwert", (s) => (s.target_flow_temp_c == null ? "–" : `${decimal(s.target_flow_temp_c)} °C`)],
    [
      "Nachtabsenkung",
      ({ night_setback: n }) =>
        n?.enabled ? `${n.start_time}–${n.end_time}, −${decimal(n.reduction_k)} K` : "Aus",
    ],
  ],
  gateways: [
    ["Heizungsanlage", (s, all) => referenceLabel(all, "heating-systems", s.heating_system)],
    ["Firmware", (s) => s.firmware_version],
  ],
};

function StatusBadge({ entity }: { entity: Entity }) {
  const problem = entity.file_error ?? entity.last_error;
  const [text, style] = problem
    ? ["Fehler", "bg-red-50 text-red-800"]
    : entity.backend_id
      ? ["Registriert", "bg-teal-50 text-teal-800"]
      : ["Nur lokal", "bg-amber-50 text-amber-800"];
  return (
    <>
      <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${style}`}>{text}</span>
      {problem && <p className="mt-1 max-w-xs text-xs break-words text-red-800">{problem}</p>}
    </>
  );
}

export function EntityTable({ kind, entities, onEdit, onDelete }: Props) {
  const rows = entities[kind];
  const columns = COLUMNS[kind];
  if (rows.length === 0) {
    return <p className="p-8 text-center text-sm text-slate-500">Noch keine Einträge.</p>;
  }
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-sm">
        <thead className="border-b border-slate-200 text-slate-500">
          <tr>
            {["Name", ...columns.map(([title]) => title), "Status"].map((title) => (
              <th key={title} scope="col" className="px-4 py-3 font-medium whitespace-nowrap">
                {title}
              </th>
            ))}
            <th scope="col" className="px-4 py-3">
              <span className="sr-only">Aktionen</span>
            </th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {rows.map((entity) => (
            <tr key={entity.name} className="align-top">
              <td className="px-4 py-3">
                <div className="font-medium">{displayName(entity)}</div>
                <div className="text-xs text-slate-500">{entity.name}</div>
              </td>
              {columns.map(([title, cell]) => (
                <td key={title} className="px-4 py-3">
                  {entity.settings ? cell(entity.settings, entities) : "–"}
                </td>
              ))}
              <td className="px-4 py-3">
                <StatusBadge entity={entity} />
              </td>
              <td className="px-4 py-3 text-right whitespace-nowrap">
                <button
                  type="button"
                  className="btn text-teal-800 hover:bg-teal-50"
                  disabled={!entity.settings}
                  aria-label={`${displayName(entity)} bearbeiten`}
                  onClick={() => onEdit(entity)}
                >
                  Bearbeiten
                </button>
                <button
                  type="button"
                  className="btn text-red-700 hover:bg-red-50"
                  aria-label={`${displayName(entity)} löschen`}
                  onClick={() => onDelete(entity)}
                >
                  Löschen
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
