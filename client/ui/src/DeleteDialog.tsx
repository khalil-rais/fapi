import { useState } from "react";
import type { Entity } from "./api";
import { Dialog } from "./Dialog";
import { displayName } from "./model";

interface Props {
  entity: Entity;
  singular: string;
  onDelete: () => Promise<void>;
  onClose: () => void;
}

export function DeleteDialog({ entity, singular, onDelete, onClose }: Props) {
  const [error, setError] = useState("");
  const [deleting, setDeleting] = useState(false);

  async function confirm() {
    setDeleting(true);
    try {
      await onDelete();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : String(reason));
      setDeleting(false);
    }
  }

  return (
    <Dialog title={`${singular} löschen`} onClose={onClose}>
      <div className="space-y-3 text-sm text-slate-700">
        <p>
          <strong>{displayName(entity)}</strong> wird mit Einstellungen und Schlüsseln endgültig
          gelöscht.
        </p>
        {entity.backend_id && <p>Im Backend wird der Eintrag archiviert, Messwerte und Befehle bleiben erhalten.</p>}
        {error && (
          <p role="alert" className="rounded-md bg-red-50 px-3 py-2 text-red-800">
            {error}
          </p>
        )}
      </div>
      <div className="mt-6 flex justify-end gap-2">
        <button type="button" className="btn btn-secondary" onClick={onClose}>
          Abbrechen
        </button>
        <button type="button" className="btn btn-danger" disabled={deleting} onClick={confirm}>
          Löschen
        </button>
      </div>
    </Dialog>
  );
}
