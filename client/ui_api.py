"""Verwaltung für die UI: CRUD auf dem Ordner der Entitäten und am Backend."""

import secrets
from datetime import UTC, datetime
from typing import Annotated, Any, Literal, NoReturn
from uuid import UUID

import httpx2
from fastapi import APIRouter, Body, Depends, HTTPException, Request
from fastapi.security import APIKeyHeader
from pydantic import BaseModel, ValidationError

from client.config import ClientSettings
from client.schemas import GatewaySettings, HeatingSystemSettings
from client.store import BUILDINGS, GATEWAYS, HEATING_SYSTEMS, Entity, EntityStore, Kind

KindName = Literal["buildings", "heating-systems", "gateways"]
KINDS: dict[str, Kind[Any, Any]] = {
    "buildings": BUILDINGS,
    "heating-systems": HEATING_SYSTEMS,
    "gateways": GATEWAYS,
}

ui_key_header = APIKeyHeader(
    name="X-UI-Key", auto_error=False, description="`UI_API_KEY` des Clients"
)


async def require_ui_key(
    request: Request, provided: Annotated[str | None, Depends(ui_key_header)]
) -> None:
    settings: ClientSettings = request.app.state.settings
    expected = settings.ui_api_key.get_secret_value()
    if (
        not expected
        or provided is None
        or not secrets.compare_digest(provided.encode(), expected.encode())
    ):
        raise HTTPException(401, {"message": "Ungültiger oder fehlender UI-Schlüssel."})


router = APIRouter(prefix="/api/ui", tags=["ui"], dependencies=[Depends(require_ui_key)])
Settings = Annotated[dict[str, Any], Body(description="Einstellungen der Entität")]


class EntityView(BaseModel):
    name: str
    settings: dict[str, Any] | None = None
    backend_id: UUID | None = None
    last_sync_at: datetime | None = None
    last_error: str | None = None
    # Gesetzt, wenn die entity.json nicht lesbar ist.
    file_error: str | None = None


def _view(entity: Entity[Any, Any]) -> EntityView:
    try:
        current = entity.read()
    except (ValueError, KeyError):
        return EntityView(name=entity.name, file_error="entity.json ist ungültig.")
    return EntityView(
        name=entity.name,
        settings=current.settings.model_dump(mode="json"),
        backend_id=current.status.backend_id,
        last_sync_at=current.status.last_sync_at,
        last_error=current.status.last_error,
    )


def _store(request: Request) -> EntityStore:
    store: EntityStore = request.app.state.store
    return store


def _get(store: EntityStore, kind: Kind[Any, Any], name: str) -> Entity[Any, Any]:
    for entity in store.entities(kind):
        if entity.name == name:
            return entity
    raise HTTPException(404, {"message": f"{kind.folder}/{name} nicht gefunden."})


def _reject(status: int, message: str, fields: dict[str, str] | None = None) -> NoReturn:
    raise HTTPException(status, {"message": message, "fields": fields or {}})


_MESSAGES = {
    "missing": "Pflichtfeld.",
    "string_too_short": "Pflichtfeld.",
    "string_type": "Pflichtfeld.",
    "float_type": "Bitte eine Zahl angeben.",
    "string_too_long": "Höchstens {max_length} Zeichen.",
    "greater_than": "Muss größer als {gt} sein.",
    "greater_than_equal": "Muss mindestens {ge} sein.",
    "less_than_equal": "Darf höchstens {le} sein.",
    "string_pattern_mismatch": "Ungültiges Format.",
    "extra_forbidden": "Unbekanntes Feld.",
}


def _validate(kind: Kind[Any, Any], values: dict[str, Any]) -> BaseModel:
    try:
        settings: BaseModel = kind.settings_type.model_validate(values)
    except ValidationError as exc:
        fields = {}
        for error in exc.errors():
            template = _MESSAGES.get(error["type"])
            message = (
                template.format(**error.get("ctx", {}))
                if template
                else error["msg"].removeprefix("Value error, ")
            )
            fields[".".join(map(str, error["loc"]))] = message
        _reject(422, "Bitte die markierten Felder prüfen.", fields)
    return settings


def _check_relations(store: EntityStore, settings: BaseModel, own_name: str | None) -> None:
    """Prüft, was ein einzelnes Modell nicht prüfen kann: Zuordnung und Seriennummer."""
    if isinstance(settings, HeatingSystemSettings):
        if settings.building not in {e.name for e in store.entities(BUILDINGS)}:
            _reject(422, "Gebäude nicht gefunden.", {"building": "Bitte ein Gebäude wählen."})
    elif isinstance(settings, GatewaySettings):
        if settings.heating_system not in {e.name for e in store.entities(HEATING_SYSTEMS)}:
            _reject(422, "Anlage nicht gefunden.", {"heating_system": "Bitte eine Anlage wählen."})
        for other in map(_view, store.entities(GATEWAYS)):
            serial = (other.settings or {}).get("serial_number")
            if other.name != own_name and serial == settings.serial_number:
                message = f"Seriennummer wird bereits von {other.name} verwendet."
                _reject(409, message, {"serial_number": "Bereits vergeben."})


async def _backend_request(
    request: Request,
    method: str,
    path: str,
    api_key: str,
    json: dict[str, Any] | None = None,
) -> httpx2.Response:
    config: ClientSettings = request.app.state.settings
    headers = {"X-API-Key": api_key}
    existing: httpx2.AsyncClient | None = getattr(request.app.state, "backend_http", None)
    try:
        if existing is not None:
            return await existing.request(method, path, headers=headers, json=json)
        async with httpx2.AsyncClient(base_url=config.backend_url, timeout=10) as http:
            return await http.request(method, path, headers=headers, json=json)
    except httpx2.HTTPError:
        _reject(502, "Backend ist nicht erreichbar.")


def _entity_backend_key(entity: Entity[Any, Any], config: ClientSettings) -> str:
    return (
        entity.keys().backend_api_key.get_secret_value()
        or config.new_entity_backend_api_key.get_secret_value()
    )


def _backend_create_payload(
    store: EntityStore, kind_name: KindName, settings: BaseModel
) -> dict[str, Any]:
    payload = settings.model_dump(mode="json", exclude={"night_setback"})
    if kind_name == "heating-systems":
        payload["building_id"] = _parent_backend_id(store, BUILDINGS, payload, "building")
    elif kind_name == "gateways":
        payload["heating_system_id"] = _parent_backend_id(
            store, HEATING_SYSTEMS, payload, "heating_system"
        )
    return payload


def _parent_backend_id(
    store: EntityStore, kind: Kind[Any, Any], payload: dict[str, Any], field: str
) -> str:
    """Entfernt den Ordnernamen aus `payload` und liefert die zugehörige Backend-ID."""
    parent = store.find(kind, payload.pop(field))
    backend_id = _view(parent).backend_id if parent is not None else None
    if backend_id is None:
        message = "Noch nicht am Backend registriert."
        _reject(
            409, f"Die gewählte Zuordnung ist noch nicht registriert ({field}).", {field: message}
        )
    return str(backend_id)


def _check_response(response: httpx2.Response) -> None:
    if response.status_code >= 400:
        _reject(502, f"Backend antwortete mit HTTP {response.status_code}.")


# `async def` ohne await: Dateizugriffe laufen so nacheinander in der Event-Loop.
@router.get("/backend/meta", summary="Backend-Metadaten (GET /api/v1/meta)")
async def get_backend_meta(request: Request) -> dict[str, Any]:
    config: ClientSettings = request.app.state.settings
    key = config.new_entity_backend_api_key.get_secret_value()
    response = await _backend_request(request, "GET", "/api/v1/meta", key)
    _check_response(response)
    data: dict[str, Any] = response.json()
    return data


@router.get("/{kind_name}", summary="Entitäten auflisten")
async def list_entities(kind_name: KindName, request: Request) -> list[EntityView]:
    return [_view(entity) for entity in _store(request).entities(KINDS[kind_name])]


@router.post("/{kind_name}", status_code=201, summary="Entität anlegen")
async def create_entity(kind_name: KindName, values: Settings, request: Request) -> EntityView:
    store, kind = _store(request), KINDS[kind_name]
    settings = _validate(kind, values)
    _check_relations(store, settings, None)
    label = settings.serial_number if isinstance(settings, GatewaySettings) else values["name"]
    config: ClientSettings = request.app.state.settings
    key = config.new_entity_backend_api_key.get_secret_value()
    payload = _backend_create_payload(store, kind_name, settings)
    response = await _backend_request(request, "POST", f"/api/v1/{kind_name}", key, json=payload)
    if response.status_code == 409 and isinstance(settings, GatewaySettings):
        message = "Die Seriennummer ist im Backend bereits vergeben."
        _reject(409, message, {"serial_number": "Bereits vergeben."})
    _check_response(response)
    backend_id = UUID(response.json()["id"])
    entity = store.create(kind, label, settings, key)
    entity.update_status(backend_id=backend_id, last_sync_at=datetime.now(UTC), last_error=None)
    return _view(entity)


@router.patch("/{kind_name}/{name}", summary="Einstellungen ändern")
async def update_entity(
    kind_name: KindName, name: str, changes: Settings, request: Request
) -> EntityView:
    store, kind = _store(request), KINDS[kind_name]
    entity = _get(store, kind, name)
    current = _view(entity)
    if current.settings is None:
        _reject(409, "entity.json ist ungültig und muss von Hand korrigiert werden.")
    settings = _validate(kind, current.settings | changes)
    merged = settings.model_dump(mode="json")
    if current.backend_id is not None:
        # Das Backend kennt die Zuordnung bereits, sie würde sonst auseinanderlaufen.
        fixed = {key for key in kind.fixed_settings if merged[key] != current.settings[key]}
        if fixed:
            message = "Nach der Registrierung nicht mehr änderbar."
            _reject(409, message, dict.fromkeys(fixed, message))
    _check_relations(store, settings, name)
    if current.backend_id is not None:
        backend_changes = {k: v for k, v in changes.items() if k != "night_setback"}
        if backend_changes:
            config: ClientSettings = request.app.state.settings
            key = _entity_backend_key(entity, config)
            response = await _backend_request(
                request,
                "PATCH",
                f"/api/v1/{kind_name}/{current.backend_id}",
                key,
                json=backend_changes,
            )
            _check_response(response)
    entity.update_settings(changes)
    if current.backend_id is not None:
        entity.update_status(last_sync_at=datetime.now(UTC), last_error=None)
    return _view(entity)


@router.delete("/{kind_name}/{name}", status_code=204, summary="Entität löschen")
async def delete_entity(kind_name: KindName, name: str, request: Request) -> None:
    store, kind = _store(request), KINDS[kind_name]
    entity = _get(store, kind, name)
    children: tuple[Kind[Any, Any], str] | None = {
        "buildings": (HEATING_SYSTEMS, "building"),
        "heating-systems": (GATEWAYS, "heating_system"),
    }.get(kind_name)
    if children is not None:
        child_kind, reference = children
        used_by = [
            child.name
            for child in map(_view, store.entities(child_kind))
            if (child.settings or {}).get(reference) == name
        ]
        if used_by:
            _reject(409, f"Wird noch verwendet von: {', '.join(used_by)}.")
    backend_id = _view(entity).backend_id
    if backend_id is not None:
        key = _entity_backend_key(entity, request.app.state.settings)
        response = await _backend_request(
            request, "POST", f"/api/v1/{kind_name}/{backend_id}/archive", key
        )
        if response.status_code != 404:  # 404: Das Backend kennt den Eintrag nicht mehr.
            _check_response(response)
    store.delete(entity)
