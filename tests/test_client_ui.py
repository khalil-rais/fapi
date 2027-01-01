import json
import uuid
from pathlib import Path
from typing import Any

import httpx2
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from client.config import ClientSettings
from client.main import create_app
from client.store import BUILDINGS, GATEWAYS, HEATING_SYSTEMS, EntityStore, slugify

BUILDING = {"name": "Schule Süd", "address": "Weg 1", "city": "Alzenau", "postal_code": "63755"}
SYSTEM = {
    "building": "rathaus",
    "name": "Kessel",
    "system_type": "gas",
    "nominal_power_kw": 20,
}
GATEWAY = {"heating_system": "gaskessel", "serial_number": "GW-9", "firmware_version": "1.0"}


@pytest.fixture
def store(tmp_path: Path) -> EntityStore:
    store = EntityStore(tmp_path / "entities")
    store.seed()
    return store


def _client(tmp_path: Path, **settings: Any) -> TestClient:
    config = ClientSettings(entities_dir=tmp_path / "entities", **settings)
    app = create_app(config)

    def _default_backend(request: httpx2.Request) -> httpx2.Response:
        if request.method == "POST" and request.url.path == "/api/v1/buildings":
            return httpx2.Response(201, json={"id": str(uuid.uuid4())})
        return httpx2.Response(200, json={})

    app.state.backend_http = httpx2.AsyncClient(
        base_url="http://backend.test", transport=httpx2.MockTransport(_default_backend)
    )
    return TestClient(app, headers={"X-UI-Key": "dev-ui-key"})


@pytest.fixture
def ui(tmp_path: Path, store: EntityStore) -> TestClient:
    return _client(tmp_path, new_entity_backend_api_key=SecretStr("backend #key"))


@pytest.mark.test_id("TC-053")
def test_ui_api_requires_its_own_key(tmp_path: Path, ui: TestClient) -> None:
    for key in ("", "falsch", "dev-client-rathaus"):
        for method in ("GET", "POST"):
            response = ui.request(method, "/api/ui/buildings", headers={"X-UI-Key": key})
            assert response.status_code == 401
    assert ui.delete("/api/ui/buildings/rathaus", headers={"X-UI-Key": ""}).status_code == 401
    assert ui.get("/api/ui/buildings").status_code == 200

    locked = _client(tmp_path, ui_api_key=SecretStr(""))
    assert locked.get("/api/ui/buildings", headers={"X-UI-Key": ""}).status_code == 401


@pytest.mark.test_id("TC-054")
def test_crud_changes_folder_and_json(tmp_path: Path, ui: TestClient, store: EntityStore) -> None:
    created = ui.post("/api/ui/buildings", json=BUILDING)
    assert created.status_code == 201
    assert created.json()["name"] == "schule-sued"
    assert created.json()["backend_id"] is not None
    folder = tmp_path / "entities/buildings/schule-sued"
    assert (folder / ".env").stat().st_mode & 0o077 == 0
    entity = store.find(BUILDINGS, "schule-sued")
    assert entity is not None
    keys = entity.keys()
    assert keys.backend_api_key.get_secret_value() == "backend #key"
    assert len(keys.client_api_key.get_secret_value()) >= 32
    assert keys.client_api_key.get_secret_value() not in ui.get("/api/ui/buildings").text

    # Gleicher Name überschreibt nichts, sondern erhält einen eigenen Ordner.
    assert ui.post("/api/ui/buildings", json=BUILDING).json()["name"] == "schule-sued-2"

    changed = ui.patch("/api/ui/buildings/schule-sued", json={"city": "Hanau"})
    assert changed.json()["settings"] == BUILDING | {"city": "Hanau"}
    assert entity.read().settings.city == "Hanau"

    assert ui.delete("/api/ui/buildings/schule-sued").status_code == 204
    assert not folder.exists()
    assert ui.delete("/api/ui/buildings/schule-sued").status_code == 404


@pytest.mark.test_id("TC-055")
def test_invalid_input_names_the_fields(ui: TestClient) -> None:
    setback = {"enabled": True, "start_time": "22:00", "end_time": "05:00", "reduction_k": 99}
    cases: list[tuple[str, dict[str, Any], int, str]] = [
        ("buildings", BUILDING | {"name": ""}, 422, "name"),
        ("heating-systems", SYSTEM | {"nominal_power_kw": 0}, 422, "nominal_power_kw"),
        ("heating-systems", SYSTEM | {"building": "../rathaus"}, 422, "building"),
        ("heating-systems", SYSTEM | {"night_setback": setback}, 422, "night_setback.reduction_k"),
        ("gateways", GATEWAY | {"heating_system": "fehlt"}, 422, "heating_system"),
        ("gateways", GATEWAY | {"serial_number": "GW-CLIENT-001"}, 409, "serial_number"),
    ]
    for kind, body, status, field in cases:
        before = ui.get(f"/api/ui/{kind}").json()
        response = ui.post(f"/api/ui/{kind}", json=body)
        assert response.status_code == status, field
        assert field in response.json()["detail"]["fields"]
        assert ui.get(f"/api/ui/{kind}").json() == before


@pytest.mark.test_id("TC-056")
def test_relations_are_protected(ui: TestClient, store: EntityStore) -> None:
    response = ui.delete("/api/ui/buildings/rathaus")
    assert response.status_code == 409
    assert "gaskessel" in response.json()["detail"]["message"]
    assert ui.delete("/api/ui/heating-systems/gaskessel").status_code == 409

    # Vor der Registrierung ist die Zuordnung änderbar, danach nicht mehr.
    url = "/api/ui/gateways/gateway-gaskessel"
    assert ui.patch(url, json={"heating_system": "waermepumpe"}).status_code == 200
    gateway = store.find(GATEWAYS, "gateway-gaskessel")
    assert gateway is not None
    gateway.update_status(backend_id=uuid.uuid4())
    assert ui.patch(url, json={"heating_system": "gaskessel"}).status_code == 409
    assert ui.patch(url, json={"firmware_version": "2.0"}).status_code == 200
    assert gateway.read().status.backend_id is not None


@pytest.mark.test_id("TC-057")
def test_broken_files_and_deleted_examples(
    tmp_path: Path, ui: TestClient, store: EntityStore
) -> None:
    (tmp_path / "entities/gateways/gateway-gaskessel/entity.json").write_text("{kaputt")
    broken, intact = ui.get("/api/ui/gateways").json()
    assert broken["file_error"] and broken["settings"] is None
    assert intact["settings"]["serial_number"] == "GW-CLIENT-002"

    for path in (
        "gateways/gateway-gaskessel",
        "gateways/gateway-waermepumpe",
        "heating-systems/gaskessel",
        "heating-systems/waermepumpe",
        "buildings/rathaus",
    ):
        assert ui.delete(f"/api/ui/{path}").status_code == 204
    # Gelöschte Beispiele kehren beim nächsten Start nicht zurück.
    assert store.seed() is False
    assert ui.get("/api/ui/buildings").json() == []


@pytest.mark.test_id("TC-058")
def test_ui_is_served_next_to_the_api(tmp_path: Path, store: EntityStore) -> None:
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<title>UI</title>")
    client = _client(tmp_path, ui_dir=dist)
    assert "<title>UI</title>" in client.get("/").text
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/api/ui/buildings").status_code == 200
    assert client.get("/../entities/buildings/rathaus/.env").status_code == 404


@pytest.mark.test_id("TC-059")
@pytest.mark.parametrize(
    ("label", "expected"),
    [("Wärmepumpe 2", "waermepumpe-2"), ("../../etc", "etc"), ("  ", "entitaet"), ("Café", "cafe")],
)
def test_folder_names_are_safe(label: str, expected: str) -> None:
    assert slugify(label) == expected


@pytest.mark.test_id("TC-060")
def test_backend_meta_proxy(tmp_path: Path, store: EntityStore) -> None:
    import httpx2

    seen_headers: dict[str, str] = {}

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen_headers.update(request.headers)
        assert request.url.path == "/api/v1/meta"
        return httpx2.Response(200, json={"service": "ThermoPilot", "api_version": "v1"})

    app = create_app(
        ClientSettings(
            entities_dir=tmp_path / "entities",
            new_entity_backend_api_key=SecretStr("secret-backend-key"),
        )
    )
    app.state.backend_http = httpx2.AsyncClient(
        base_url="http://backend.test", transport=httpx2.MockTransport(handler)
    )
    client = TestClient(app, headers={"X-UI-Key": "dev-ui-key"})

    assert client.get("/api/ui/backend/meta", headers={"X-UI-Key": ""}).status_code == 401
    response = client.get("/api/ui/backend/meta")
    assert response.status_code == 200
    assert response.json() == {"service": "ThermoPilot", "api_version": "v1"}
    assert seen_headers.get("x-api-key") == "secret-backend-key"


@pytest.mark.test_id("TC-061")
def test_building_crud_syncs_with_backend(tmp_path: Path, store: EntityStore) -> None:
    calls: list[tuple[str, str, dict[str, Any] | None]] = []
    building_id = str(uuid.uuid4())

    def handler(request: httpx2.Request) -> httpx2.Response:
        body = json.loads(request.content) if request.content else None
        calls.append((request.method, request.url.path, body))
        if request.method == "POST" and request.url.path == "/api/v1/buildings":
            return httpx2.Response(201, json={"id": building_id})
        return httpx2.Response(200, json={"id": building_id})

    app = create_app(ClientSettings(entities_dir=tmp_path / "entities"))
    app.state.backend_http = httpx2.AsyncClient(
        base_url="http://backend.test", transport=httpx2.MockTransport(handler)
    )
    client = TestClient(app, headers={"X-UI-Key": "dev-ui-key"})

    created = client.post("/api/ui/buildings", json=BUILDING)
    assert created.status_code == 201
    assert created.json()["backend_id"] == building_id

    updated = client.patch("/api/ui/buildings/schule-sued", json={"city": "Hanau"})
    assert updated.status_code == 200

    deleted = client.delete("/api/ui/buildings/schule-sued")
    assert deleted.status_code == 204

    assert calls == [
        ("POST", "/api/v1/buildings", BUILDING),
        ("PATCH", f"/api/v1/buildings/{building_id}", {"city": "Hanau"}),
        ("POST", f"/api/v1/buildings/{building_id}/archive", None),
    ]


@pytest.mark.test_id("TC-062")
def test_heating_system_crud_syncs_with_backend(tmp_path: Path, store: EntityStore) -> None:
    calls: list[tuple[str, str, dict[str, Any] | None]] = []
    building_id = uuid.uuid4()
    system_id = str(uuid.uuid4())
    rathaus = store.find(BUILDINGS, "rathaus")
    assert rathaus is not None
    rathaus.update_status(backend_id=building_id)

    def handler(request: httpx2.Request) -> httpx2.Response:
        body = json.loads(request.content) if request.content else None
        calls.append((request.method, request.url.path, body))
        if request.method == "POST" and request.url.path == "/api/v1/heating-systems":
            return httpx2.Response(201, json={"id": system_id})
        return httpx2.Response(200, json={"id": system_id})

    app = create_app(ClientSettings(entities_dir=tmp_path / "entities"))
    app.state.backend_http = httpx2.AsyncClient(
        base_url="http://backend.test", transport=httpx2.MockTransport(handler)
    )
    client = TestClient(app, headers={"X-UI-Key": "dev-ui-key"})

    created = client.post("/api/ui/heating-systems", json=SYSTEM)
    assert created.status_code == 201
    assert created.json()["backend_id"] == system_id

    updated = client.patch("/api/ui/heating-systems/kessel", json={"target_flow_temp_c": 65})
    assert updated.status_code == 200

    # Rein lokale Nachtabsenkung löst keinen Backend-Aufruf aus.
    local_only = client.patch(
        "/api/ui/heating-systems/kessel",
        json={"night_setback": {"enabled": False}},
    )
    assert local_only.status_code == 200

    deleted = client.delete("/api/ui/heating-systems/kessel")
    assert deleted.status_code == 204

    assert calls == [
        (
            "POST",
            "/api/v1/heating-systems",
            {
                "building_id": str(building_id),
                "name": "Kessel",
                "system_type": "gas",
                "nominal_power_kw": 20.0,
                "location": None,
                "target_flow_temp_c": None,
            },
        ),
        ("PATCH", f"/api/v1/heating-systems/{system_id}", {"target_flow_temp_c": 65}),
        ("POST", f"/api/v1/heating-systems/{system_id}/archive", None),
    ]


@pytest.mark.test_id("TC-063")
def test_gateway_crud_syncs_with_backend(tmp_path: Path, store: EntityStore) -> None:
    calls: list[tuple[str, str, dict[str, Any] | None]] = []
    gateway_id, system_id = str(uuid.uuid4()), uuid.uuid4()
    create_status = [409, 500, 201]

    def handler(request: httpx2.Request) -> httpx2.Response:
        calls.append((request.method, request.url.path, json.loads(request.content or b"null")))
        return httpx2.Response(
            create_status.pop(0) if request.url.path == "/api/v1/gateways" else 200,
            json={"id": gateway_id},
        )

    client = _client(tmp_path)
    client.app.state.backend_http = httpx2.AsyncClient(  # type: ignore[attr-defined]
        base_url="http://backend.test", transport=httpx2.MockTransport(handler)
    )

    # Ohne registrierte Anlage gibt es keine ID, auf die das Backend verweisen könnte.
    rejected = client.post("/api/ui/gateways", json=GATEWAY)
    assert rejected.status_code == 409
    assert "heating_system" in rejected.json()["detail"]["fields"]
    assert calls == []

    system = store.find(HEATING_SYSTEMS, "gaskessel")
    assert system is not None
    system.update_status(backend_id=system_id)

    # Lehnt das Backend ab, entsteht auch kein Ordner.
    for expected in (409, 502):
        assert client.post("/api/ui/gateways", json=GATEWAY).status_code == expected
        assert store.find(GATEWAYS, "gw-9") is None
    calls.clear()

    created = client.post("/api/ui/gateways", json=GATEWAY)
    assert created.json()["backend_id"] == gateway_id
    url = "/api/ui/gateways/gw-9"
    assert client.patch(url, json={"firmware_version": "2.0"}).status_code == 200
    assert client.delete(url).status_code == 204
    assert store.find(GATEWAYS, "gw-9") is None

    assert calls == [
        (
            "POST",
            "/api/v1/gateways",
            {
                "heating_system_id": str(system_id),
                "serial_number": "GW-9",
                "firmware_version": "1.0",
            },
        ),
        ("PATCH", f"/api/v1/gateways/{gateway_id}", {"firmware_version": "2.0"}),
        ("POST", f"/api/v1/gateways/{gateway_id}/archive", None),
    ]
