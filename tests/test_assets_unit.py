import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.api.v1.buildings import get_building_service
from app.api.v1.gateways import get_gateway_service
from app.api.v1.heating_systems import get_heating_system_service
from app.core.config import Settings
from app.db.base import utc_now
from app.main import create_app
from app.models.building import Building
from app.models.enums import GatewayStatus, SystemType
from app.models.gateway import Gateway
from app.models.heating_system import HeatingSystem
from app.services.building import BuildingService
from app.services.gateway import GatewayService
from app.services.heating_system import HeatingSystemService

HEADERS = {"X-API-Key": "test-key"}


class InMemoryBuildingRepo:
    def __init__(self) -> None:
        self._items: dict[uuid.UUID, Building] = {}

    async def create(self, data: dict[str, Any]) -> Building:
        now = utc_now()
        item = Building(id=uuid.uuid4(), is_archived=False, created_at=now, updated_at=now, **data)
        self._items[item.id] = item
        return item

    async def get(self, building_id: uuid.UUID) -> Building | None:
        return self._items.get(building_id)

    async def list(
        self,
        *,
        limit: int,
        offset: int,
        city: str | None = None,
        is_archived: bool | None = None,
    ) -> tuple[list[Building], int]:
        rows = list(self._items.values())
        if city is not None:
            rows = [r for r in rows if r.city.lower() == city.lower()]
        if is_archived is not None:
            rows = [r for r in rows if r.is_archived == is_archived]
        return rows[offset : offset + limit], len(rows)

    async def update(self, building: Building, data: dict[str, Any]) -> Building:
        for key, value in data.items():
            setattr(building, key, value)
        building.updated_at = utc_now()
        return building


class InMemoryHeatingSystemRepo:
    def __init__(self) -> None:
        self._items: dict[uuid.UUID, HeatingSystem] = {}

    async def create(self, data: dict[str, Any]) -> HeatingSystem:
        now = utc_now()
        item = HeatingSystem(
            id=uuid.uuid4(), is_archived=False, created_at=now, updated_at=now, **data
        )
        self._items[item.id] = item
        return item

    async def get(self, system_id: uuid.UUID) -> HeatingSystem | None:
        return self._items.get(system_id)

    async def list(
        self,
        *,
        limit: int,
        offset: int,
        building_id: uuid.UUID | None = None,
        system_type: SystemType | None = None,
        is_archived: bool | None = None,
    ) -> tuple[list[HeatingSystem], int]:
        rows = list(self._items.values())
        if building_id is not None:
            rows = [r for r in rows if r.building_id == building_id]
        if system_type is not None:
            rows = [r for r in rows if r.system_type == system_type]
        if is_archived is not None:
            rows = [r for r in rows if r.is_archived == is_archived]
        return rows[offset : offset + limit], len(rows)

    async def update(self, system: HeatingSystem, data: dict[str, Any]) -> HeatingSystem:
        for key, value in data.items():
            setattr(system, key, value)
        system.updated_at = utc_now()
        return system


class InMemoryGatewayRepo:
    def __init__(self) -> None:
        self._items: dict[uuid.UUID, Gateway] = {}

    async def create(self, data: dict[str, Any]) -> Gateway:
        now = utc_now()
        item = Gateway(
            id=uuid.uuid4(),
            last_seen_at=None,
            is_archived=False,
            created_at=now,
            updated_at=now,
            **data,
        )
        self._items[item.id] = item
        return item

    async def get(self, gateway_id: uuid.UUID) -> Gateway | None:
        return self._items.get(gateway_id)

    async def get_by_serial(self, serial_number: str) -> Gateway | None:
        return next(
            (
                g
                for g in self._items.values()
                if g.serial_number == serial_number and not g.is_archived
            ),
            None,
        )

    async def list(
        self,
        *,
        limit: int,
        offset: int,
        heating_system_id: uuid.UUID | None = None,
        status: GatewayStatus | None = None,
        is_archived: bool | None = None,
    ) -> tuple[list[Gateway], int]:
        rows = list(self._items.values())
        if heating_system_id is not None:
            rows = [r for r in rows if r.heating_system_id == heating_system_id]
        if status is not None:
            rows = [r for r in rows if r.status == status]
        if is_archived is not None:
            rows = [r for r in rows if r.is_archived == is_archived]
        return rows[offset : offset + limit], len(rows)

    async def update(self, gateway: Gateway, data: dict[str, Any]) -> Gateway:
        for key, value in data.items():
            setattr(gateway, key, value)
        gateway.updated_at = utc_now()
        return gateway


def _make_client() -> TestClient:
    building_repo = InMemoryBuildingRepo()
    system_repo = InMemoryHeatingSystemRepo()
    gateway_repo = InMemoryGatewayRepo()

    app = create_app(Settings(api_key=SecretStr("test-key")))
    app.dependency_overrides[get_building_service] = lambda: BuildingService(building_repo)
    app.dependency_overrides[get_heating_system_service] = lambda: HeatingSystemService(
        system_repo, building_repo
    )
    app.dependency_overrides[get_gateway_service] = lambda: GatewayService(
        gateway_repo, system_repo
    )
    return TestClient(app)


@pytest.mark.test_id("TC-013")
def test_building_crud_archive_filter_and_pagination() -> None:
    client = _make_client()

    b1 = client.post(
        "/api/v1/buildings",
        headers=HEADERS,
        json={
            "name": "Haus A",
            "address": "Hauptstr. 1",
            "city": "Alzenau",
            "postal_code": "63755",
        },
    )
    assert b1.status_code == 201
    b1_id = b1.json()["id"]

    b2 = client.post(
        "/api/v1/buildings",
        headers=HEADERS,
        json={"name": "Haus B", "address": "Ringstr. 2", "city": "München", "postal_code": "80331"},
    )
    assert b2.status_code == 201

    patched = client.patch(
        f"/api/v1/buildings/{b1_id}", headers=HEADERS, json={"name": "Haus A (Saniert)"}
    )
    assert patched.status_code == 200
    assert patched.json()["name"] == "Haus A (Saniert)"

    archived = client.post(f"/api/v1/buildings/{b1_id}/archive", headers=HEADERS)
    assert archived.status_code == 200
    assert archived.json()["is_archived"] is True

    active_list = client.get("/api/v1/buildings?is_archived=false", headers=HEADERS)
    assert active_list.status_code == 200
    assert active_list.json()["total"] == 1
    assert active_list.json()["items"][0]["city"] == "München"

    paged = client.get("/api/v1/buildings?limit=1&offset=1", headers=HEADERS)
    assert paged.status_code == 200
    assert paged.json()["total"] == 2
    assert len(paged.json()["items"]) == 1

    missing = client.get(f"/api/v1/buildings/{uuid.uuid4()}", headers=HEADERS)
    assert missing.status_code == 404


@pytest.mark.test_id("TC-014")
def test_heating_system_and_gateway_lifecycle() -> None:
    client = _make_client()

    # Anlage für nicht existierendes Gebäude -> 404
    bad_sys = client.post(
        "/api/v1/heating-systems",
        headers=HEADERS,
        json={
            "building_id": str(uuid.uuid4()),
            "name": "Kessel 1",
            "system_type": "gas",
            "nominal_power_kw": 120.0,
        },
    )
    assert bad_sys.status_code == 404

    building_id = client.post(
        "/api/v1/buildings",
        headers=HEADERS,
        json={
            "name": "Objekt 1",
            "address": "Siemensstr. 30",
            "city": "Alzenau",
            "postal_code": "63755",
        },
    ).json()["id"]

    sys_resp = client.post(
        "/api/v1/heating-systems",
        headers=HEADERS,
        json={
            "building_id": building_id,
            "name": "Wärmepumpe Nord",
            "system_type": "heat_pump",
            "nominal_power_kw": 85.5,
            "location": "Heizungsraum Nord",
            "target_flow_temp_c": 52.0,
        },
    )
    assert sys_resp.status_code == 201
    system_id = sys_resp.json()["id"]

    filtered_sys = client.get(
        f"/api/v1/heating-systems?building_id={building_id}&system_type=heat_pump",
        headers=HEADERS,
    )
    assert filtered_sys.status_code == 200
    assert filtered_sys.json()["total"] == 1

    gw_resp = client.post(
        "/api/v1/gateways",
        headers=HEADERS,
        json={
            "heating_system_id": system_id,
            "serial_number": "GW-2026-0001",
            "firmware_version": "1.4.2",
        },
    )
    assert gw_resp.status_code == 201
    gw_id = gw_resp.json()["id"]
    assert gw_resp.json()["status"] == "offline"

    # Doppelte Seriennummer -> 409 Conflict
    dup_gw = client.post(
        "/api/v1/gateways",
        headers=HEADERS,
        json={
            "heating_system_id": system_id,
            "serial_number": "GW-2026-0001",
            "firmware_version": "1.4.2",
        },
    )
    assert dup_gw.status_code == 409

    # Status und Firmware aktualisieren
    updated_gw = client.patch(
        f"/api/v1/gateways/{gw_id}",
        headers=HEADERS,
        json={"status": "online", "firmware_version": "1.5.0"},
    )
    assert updated_gw.status_code == 200
    assert updated_gw.json()["status"] == "online"
    assert updated_gw.json()["firmware_version"] == "1.5.0"

    online_gws = client.get(
        f"/api/v1/gateways?heating_system_id={system_id}&status=online", headers=HEADERS
    )
    assert online_gws.status_code == 200
    assert online_gws.json()["total"] == 1
