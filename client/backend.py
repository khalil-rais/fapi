"""Ausgehende Anfragen: registriert die Entitäten mit ihrem eigenen Schlüssel am Backend."""

import asyncio
import logging
import uuid
from datetime import UTC, datetime
from typing import Any

import httpx2
from pydantic import BaseModel

from client.schemas import EntityStatus
from client.store import BUILDINGS, GATEWAYS, HEATING_SYSTEMS, Entity, EntityStore, Kind

logger = logging.getLogger(__name__)


class SyncError(Exception):
    pass


class BackendSync:
    def __init__(self, store: EntityStore, http: httpx2.AsyncClient) -> None:
        self._store = store
        self._http = http

    async def run_until_registered(self, retry_seconds: float) -> None:
        # Abgefragt wird ein externer Dienst, ein asyncio.Event gibt es dafür nicht.
        while not await self.register_all():  # noqa: ASYNC110
            await asyncio.sleep(retry_seconds)
        logger.info("All entities registered")

    async def register_all(self) -> bool:
        """Registriert in der Reihenfolge der Abhängigkeiten: Gebäude, Anlagen, Gateways."""
        results = [
            *[await self._register(e, "buildings") for e in self._store.entities(BUILDINGS)],
            *[
                await self._register(e, "heating-systems")
                for e in self._store.entities(HEATING_SYSTEMS)
            ],
            *[await self._register(e, "gateways") for e in self._store.entities(GATEWAYS)],
        ]
        return all(results)

    async def _register[S: BaseModel, T: EntityStatus](
        self, entity: Entity[S, T], path: str
    ) -> bool:
        extra = {"entity": f"{path}/{entity.name}"}
        try:
            backend_id = await self._ensure_exists(entity, path)
            entity.update_status(
                backend_id=backend_id, last_sync_at=datetime.now(UTC), last_error=None
            )
            return True
        except (httpx2.HTTPError, SyncError) as exc:
            logger.warning("Entity registration failed", extra=extra | {"error": str(exc)})
            # Die Entität kann während der Anfrage über die UI gelöscht worden sein.
            if entity.folder.exists():
                entity.update_status(last_error=str(exc) or type(exc).__name__)
        except Exception:  # z. B. defekte entity.json: übrige Entitäten trotzdem registrieren
            logger.exception("Entity could not be processed", extra=extra)
        return False

    async def _ensure_exists[S: BaseModel, T: EntityStatus](
        self, entity: Entity[S, T], path: str
    ) -> uuid.UUID:
        current = entity.read()
        key = entity.keys().backend_api_key.get_secret_value()
        if not key:
            raise SyncError("BACKEND_API_KEY fehlt in der .env-Datei.")
        headers = {b"X-API-Key": key.encode()}

        if current.status.backend_id is not None:
            response = await self._http.get(
                f"/api/v1/{path}/{current.status.backend_id}", headers=headers
            )
            # 404: Die Datenbank wurde zurückgesetzt, die Entität wird neu angelegt.
            if response.status_code != 404:
                response.raise_for_status()
                return current.status.backend_id

        response = await self._http.post(
            f"/api/v1/{path}", headers=headers, json=self._payload(current.settings)
        )
        if response.status_code == 409:
            raise SyncError(f"Vom Backend abgelehnt: {response.json().get('detail')}")
        response.raise_for_status()
        return uuid.UUID(response.json()["id"])

    def _payload(self, settings: BaseModel) -> dict[str, Any]:
        """Ersetzt Ordnernamen durch Backend-IDs und entfernt rein lokale Einstellungen."""
        payload = settings.model_dump(mode="json", exclude={"night_setback"})
        if "building" in payload:
            payload["building_id"] = self._parent_id(BUILDINGS, payload.pop("building"))
        if "heating_system" in payload:
            payload["heating_system_id"] = self._parent_id(
                HEATING_SYSTEMS, payload.pop("heating_system")
            )
        return payload

    def _parent_id[S: BaseModel, T: EntityStatus](self, kind: Kind[S, T], name: str) -> str:
        parent = self._store.find(kind, name)
        backend_id = parent.read().status.backend_id if parent is not None else None
        if backend_id is None:
            raise SyncError(f"{kind.folder}/{name} ist nicht registriert.")
        return str(backend_id)
