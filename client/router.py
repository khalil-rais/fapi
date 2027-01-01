"""Eingehende Anfragen: prüft den Schlüssel der Entität und leitet an sie weiter."""

import secrets
from typing import Annotated, Any

from fastapi import APIRouter, Body, Depends, HTTPException, Request
from fastapi.security import APIKeyHeader
from pydantic import BaseModel, ValidationError

from client.commands import describe, execute_command
from client.schemas import (
    BuildingSettings,
    CommandAck,
    CommandMessage,
    EntityRead,
    EntityStatus,
    GatewaySettings,
    GatewayStatus,
    HeatingSystemSettings,
)
from client.store import BUILDINGS, GATEWAYS, HEATING_SYSTEMS, Entity, EntityStore, Kind

api_key_header = APIKeyHeader(
    name="X-API-Key", auto_error=False, description="`CLIENT_API_KEY` der Entität"
)
ApiKey = Annotated[str | None, Depends(api_key_header)]
Changes = Annotated[dict[str, Any], Body(description="Zu ändernde Einstellungen")]

router = APIRouter(prefix="/api/v1")


def get_store(request: Request) -> EntityStore:
    store: EntityStore = request.app.state.store
    return store


Store = Annotated[EntityStore, Depends(get_store)]


def _resolve[S: BaseModel, T: EntityStatus](
    store: EntityStore, kind: Kind[S, T], identifier: str, provided: str | None
) -> Entity[S, T]:
    entity = store.find(kind, identifier)
    if entity is None:
        raise HTTPException(404, f"{kind.folder}/{identifier} nicht gefunden.")
    expected = entity.keys().client_api_key.get_secret_value()
    # Ein fehlender Schlüssel in der .env-Datei sperrt die Entität, statt sie zu öffnen.
    if (
        not expected
        or provided is None
        or not secrets.compare_digest(provided.encode(), expected.encode())
    ):
        raise HTTPException(401, "Ungültiger oder fehlender API-Key.")
    return entity


def _change[S: BaseModel, T: EntityStatus](
    entity: Entity[S, T], kind: Kind[S, T], changes: dict[str, Any]
) -> EntityRead[S, T]:
    if fixed := sorted(kind.fixed_settings & changes.keys()):
        raise HTTPException(422, f"Nicht änderbar: {', '.join(fixed)}")
    try:
        entity.update_settings(changes)
    except ValidationError as exc:
        raise HTTPException(422, describe(exc)) from exc
    return entity.read()


# `async def` auch ohne await: Zugriffe auf die Dateien laufen so nacheinander in der Event-Loop.
@router.get("/buildings/{identifier}", tags=["buildings"], summary="Gebäude abrufen")
async def get_building(
    identifier: str, store: Store, key: ApiKey
) -> EntityRead[BuildingSettings, EntityStatus]:
    return _resolve(store, BUILDINGS, identifier, key).read()


@router.patch("/buildings/{identifier}/settings", tags=["buildings"], summary="Gebäude ändern")
async def change_building(
    identifier: str, changes: Changes, store: Store, key: ApiKey
) -> EntityRead[BuildingSettings, EntityStatus]:
    return _change(_resolve(store, BUILDINGS, identifier, key), BUILDINGS, changes)


@router.get("/heating-systems/{identifier}", tags=["heating-systems"], summary="Anlage abrufen")
async def get_heating_system(
    identifier: str, store: Store, key: ApiKey
) -> EntityRead[HeatingSystemSettings, EntityStatus]:
    return _resolve(store, HEATING_SYSTEMS, identifier, key).read()


@router.patch(
    "/heating-systems/{identifier}/settings", tags=["heating-systems"], summary="Anlage ändern"
)
async def change_heating_system(
    identifier: str, changes: Changes, store: Store, key: ApiKey
) -> EntityRead[HeatingSystemSettings, EntityStatus]:
    return _change(_resolve(store, HEATING_SYSTEMS, identifier, key), HEATING_SYSTEMS, changes)


@router.get("/gateways/{identifier}", tags=["gateways"], summary="Gateway abrufen")
async def get_gateway(
    identifier: str, store: Store, key: ApiKey
) -> EntityRead[GatewaySettings, GatewayStatus]:
    return _resolve(store, GATEWAYS, identifier, key).read()


@router.patch("/gateways/{identifier}/settings", tags=["gateways"], summary="Gateway ändern")
async def change_gateway(
    identifier: str, changes: Changes, store: Store, key: ApiKey
) -> EntityRead[GatewaySettings, GatewayStatus]:
    return _change(_resolve(store, GATEWAYS, identifier, key), GATEWAYS, changes)


@router.post(
    "/gateways/{identifier}/commands", tags=["gateways"], summary="Befehl am Gateway ausführen"
)
async def run_command(
    identifier: str, message: CommandMessage, store: Store, key: ApiKey
) -> CommandAck:
    return execute_command(store, _resolve(store, GATEWAYS, identifier, key), message)
