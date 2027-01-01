"""Entitäten als Ordner: `<art>/<name>/entity.json` und `<art>/<name>/.env`."""

import json
import os
import re
import secrets
import shutil
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from dotenv import dotenv_values
from pydantic import BaseModel

from client.schemas import (
    BuildingSettings,
    EntityKeys,
    EntityRead,
    EntityStatus,
    GatewaySettings,
    GatewayStatus,
    HeatingSystemSettings,
)

TEMPLATE_DIR = Path(__file__).parent / "entities.example"


@dataclass(frozen=True)
class Kind[S: BaseModel, T: EntityStatus]:
    folder: str
    settings_type: type[S]
    status_type: type[T]
    # Identität und Zuordnung: nach der Registrierung nicht mehr änderbar.
    fixed_settings: frozenset[str] = frozenset()


BUILDINGS = Kind("buildings", BuildingSettings, EntityStatus)
HEATING_SYSTEMS = Kind(
    "heating_systems", HeatingSystemSettings, EntityStatus, frozenset({"building"})
)
GATEWAYS = Kind(
    "gateways", GatewaySettings, GatewayStatus, frozenset({"heating_system", "serial_number"})
)


def slugify(text: str) -> str:
    """Ordnername aus einer Bezeichnung, z. B. „Wärmepumpe 2“ → `waermepumpe-2`."""
    for umlaut, replacement in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        text = text.lower().replace(umlaut, replacement)
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", ascii_text).strip("-")[:60].strip("-") or "entitaet"


class Entity[S: BaseModel, T: EntityStatus]:
    """Liest bei jedem Zugriff neu, damit Änderungen an den Dateien ohne Neustart gelten.

    Lesen und Schreiben erfolgen ohne `await` dazwischen und sind so in der Event-Loop atomar.
    """

    def __init__(self, folder: Path, kind: Kind[S, T]) -> None:
        self.folder = folder
        self._file = folder / "entity.json"
        self._env_file = folder / ".env"
        self._kind = kind
        self.name = folder.name

    def read(self) -> EntityRead[S, T]:
        raw = json.loads(self._file.read_text(encoding="utf-8"))
        return EntityRead(
            name=self.name,
            settings=self._kind.settings_type.model_validate(raw["settings"]),
            status=self._kind.status_type.model_validate(raw.get("status", {})),
        )

    def keys(self) -> EntityKeys:
        values = dotenv_values(self._env_file)
        return EntityKeys.model_validate({k.lower(): v for k, v in values.items() if v})

    def update_settings(self, changes: dict[str, Any]) -> None:
        current = self.read()
        merged = current.settings.model_dump(mode="json") | changes
        self.write(self._kind.settings_type.model_validate(merged), current.status)

    def update_status(self, **changes: Any) -> None:
        current = self.read()
        self.write(current.settings, current.status.model_copy(update=changes))

    def write(self, settings: S, status: T) -> None:
        content = {
            "settings": settings.model_dump(mode="json"),
            "status": status.model_dump(mode="json"),
        }
        # Umbenennen ist atomar: Ein Abbruch hinterlässt keine halb geschriebene Datei.
        temporary = self._file.with_suffix(".tmp")
        temporary.write_text(
            json.dumps(content, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        os.replace(temporary, self._file)


class EntityStore:
    def __init__(self, root: Path) -> None:
        self._root = root

    def seed(self, template: Path = TEMPLATE_DIR) -> bool:
        """Legt beim ersten Start die Beispiel-Entitäten an."""
        # Leere Ordner zählen mit: Bewusst gelöschte Beispiele sollen nicht wiederkehren.
        if any(
            (self._root / kind.folder).is_dir() for kind in (BUILDINGS, HEATING_SYSTEMS, GATEWAYS)
        ):
            return False
        for source in template.glob("*/*/entity.json"):
            folder = self._root / source.parent.relative_to(template)
            folder.mkdir(parents=True, exist_ok=True)
            env_file = folder / ".env"
            if not env_file.exists():
                env_file.touch(mode=0o600)
                env_file.write_bytes((source.parent / ".env.example").read_bytes())
            (folder / "entity.json").write_bytes(source.read_bytes())
        return True

    def entities[S: BaseModel, T: EntityStatus](self, kind: Kind[S, T]) -> list[Entity[S, T]]:
        files = sorted((self._root / kind.folder).glob("*/entity.json"))
        return [Entity(file.parent, kind) for file in files]

    def create[S: BaseModel, T: EntityStatus](
        self, kind: Kind[S, T], label: str, settings: S, backend_api_key: str
    ) -> Entity[S, T]:
        """Legt Ordner, .env mit neuem CLIENT_API_KEY und entity.json an."""
        slug, number = slugify(label), 1
        folder = self._root / kind.folder / slug
        while folder.exists():
            number += 1
            folder = self._root / kind.folder / f"{slug}-{number}"
        folder.mkdir(parents=True)
        env_file = folder / ".env"
        env_file.touch(mode=0o600)
        env_file.write_text(
            f"BACKEND_API_KEY='{backend_api_key}'\nCLIENT_API_KEY={secrets.token_urlsafe(24)}\n",
            encoding="utf-8",
        )
        # Zuletzt: Erst mit der entity.json wird die Entität für andere Prozesse sichtbar.
        entity = Entity(folder, kind)
        entity.write(settings, kind.status_type())
        return entity

    def delete[S: BaseModel, T: EntityStatus](self, entity: Entity[S, T]) -> None:
        shutil.rmtree(entity.folder)

    def find[S: BaseModel, T: EntityStatus](
        self, kind: Kind[S, T], identifier: str
    ) -> Entity[S, T] | None:
        """Sucht nach Ordnername oder Backend-ID, ohne aus der Eingabe einen Pfad zu bilden."""
        entities = self.entities(kind)
        for entity in entities:
            if entity.name == identifier:
                return entity
        for entity in entities:
            try:
                backend_id = entity.read().status.backend_id
            except (ValueError, KeyError):  # Eine defekte Datei darf andere nicht blockieren.
                continue
            if backend_id is not None and str(backend_id) == identifier.lower():
                return entity
        return None
