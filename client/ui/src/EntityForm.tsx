import { type FormEvent, useState } from "react";
import { ApiError, type Entities, type Entity, type Kind, type Settings } from "./api";
import { Dialog } from "./Dialog";
import { changedSettings, displayName, type Field, KINDS, toFormValues, toSettings } from "./model";

interface Props {
  kind: Kind;
  entity: Entity | null;
  entities: Entities;
  onSave: (settings: Settings) => Promise<void>;
  onClose: () => void;
}

export function EntityForm({ kind, entity, entities, onSave, onClose }: Props) {
  const { singular, fields } = KINDS[kind];
  const [values, setValues] = useState(() => toFormValues(fields, entity?.settings ?? null));
  const [error, setError] = useState<ApiError | null>(null);
  const [saving, setSaving] = useState(false);
  const registered = entity?.backend_id != null;

  async function submit(event: FormEvent) {
    event.preventDefault();
    const settings = entity?.settings
      ? changedSettings(fields, entity.settings, values)
      : toSettings(fields, values);
    if (entity && Object.keys(settings).length === 0) return onClose();
    setSaving(true);
    setError(null);
    try {
      await onSave(settings);
    } catch (reason) {
      setError(reason instanceof ApiError ? reason : new ApiError(0, String(reason)));
      setSaving(false);
    }
  }

  function control(field: Field) {
    const common = {
      id: field.key,
      disabled: field.fixed && registered,
      "aria-invalid": field.key in (error?.fields ?? {}),
      "aria-describedby": `${field.key}-hint`,
    };
    const value = values[field.key];
    const set = (next: string | boolean) =>
      setValues((current) => ({ ...current, [field.key]: next }));

    if (field.type === "checkbox") {
      return (
        <input
          {...common}
          type="checkbox"
          className="size-4 accent-teal-700"
          checked={value === true}
          onChange={(event) => set(event.target.checked)}
        />
      );
    }
    if (field.type === "select") {
      const options = field.reference
        ? entities[field.reference].map((item) => ({ value: item.name, label: displayName(item) }))
        : (field.options ?? []);
      return (
        <select
          {...common}
          className="input"
          required={field.required}
          value={String(value)}
          onChange={(event) => set(event.target.value)}
        >
          <option value="">Bitte wählen</option>
          {options.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
      );
    }
    const limits =
      field.type === "number"
        ? { min: field.min, max: field.max, step: "any" }
        : { maxLength: field.max };
    return (
      <input
        {...common}
        {...limits}
        type={field.type}
        className="input"
        required={field.required}
        value={String(value)}
        onChange={(event) => set(event.target.value)}
      />
    );
  }

  return (
    <Dialog title={entity ? `${singular} bearbeiten` : `${singular} anlegen`} onClose={onClose}>
      <form onSubmit={submit} className="space-y-4">
        {error && (
          <p role="alert" className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-800">
            {error.message}
          </p>
        )}
        {fields
          .filter((field) => !field.visibleIf || values[field.visibleIf])
          .map((field) => (
            <div
              key={field.key}
              className={field.type === "checkbox" ? "flex flex-row-reverse justify-end gap-2" : ""}
            >
              <label htmlFor={field.key} className="mb-1 block text-sm font-medium text-slate-700">
                {field.label}
                {field.required && <span aria-hidden="true"> *</span>}
              </label>
              {control(field)}
              <p id={`${field.key}-hint`} className="text-xs">
                {error?.fields[field.key] ? (
                  <span className="text-red-700">{error.fields[field.key]}</span>
                ) : (
                  field.fixed &&
                  registered && (
                    <span className="text-slate-500">Nach der Registrierung nicht änderbar.</span>
                  )
                )}
              </p>
            </div>
          ))}
        <div className="flex justify-end gap-2 pt-2">
          <button type="button" className="btn btn-secondary" onClick={onClose}>
            Abbrechen
          </button>
          <button type="submit" className="btn btn-primary" disabled={saving}>
            {saving ? "Speichert …" : "Speichern"}
          </button>
        </div>
      </form>
    </Dialog>
  );
}
