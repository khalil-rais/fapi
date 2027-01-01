import json
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx2
import pytest
from fastapi.testclient import TestClient

from app.mqtt.client import MqttClient, PublishResult
from client.backend import BackendSync
from client.config import ClientSettings
from client.main import create_app, handle_mqtt_command
from client.store import BUILDINGS, GATEWAYS, HEATING_SYSTEMS, EntityStore

GATEWAY_URL = "/api/v1/gateways/gateway-gaskessel"
GATEWAY_KEY = {"X-API-Key": "dev-client-gateway-gaskessel"}


@pytest.fixture
def store(tmp_path: Path) -> EntityStore:
    store = EntityStore(tmp_path)
    assert store.seed() is True
    return store


@pytest.fixture
def api(tmp_path: Path, store: EntityStore) -> TestClient:
    # Ohne Context-Manager läuft der Lifespan nicht: keine echten Verbindungen im Unit-Test.
    return TestClient(create_app(ClientSettings(entities_dir=tmp_path)))


def _command(target: float, command_id: uuid.UUID | None = None) -> dict[str, Any]:
    return {
        "command_id": str(command_id or uuid.uuid4()),
        "command_type": "set_flow_temperature",
        "parameters": {"target_flow_temp_c": target},
        "issued_at": datetime.now(UTC).isoformat(),
    }


def _target(store: EntityStore, name: str) -> float | None:
    system = store.find(HEATING_SYSTEMS, name)
    assert system is not None
    return system.read().settings.target_flow_temp_c


class FakeBackend:
    def __init__(self) -> None:
        self.rows: dict[str, dict[str, Any]] = {}
        self.posts: list[tuple[str, str, dict[str, Any]]] = []

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        key = request.headers.get("X-API-Key", "")
        if key == "falsch":
            return httpx2.Response(401)
        if request.method == "GET":
            found = request.url.path.rsplit("/", 1)[1] in self.rows
            return httpx2.Response(200 if found else 404)
        body = json.loads(request.content)
        self.posts.append((request.url.path, key, body))
        row_id = str(uuid.uuid4())
        self.rows[row_id] = body
        return httpx2.Response(201, json={"id": row_id})

    def sync(self, store: EntityStore) -> BackendSync:
        transport = httpx2.MockTransport(self)
        return BackendSync(
            store, httpx2.AsyncClient(base_url="http://backend", transport=transport)
        )


@pytest.mark.test_id("TC-041")
def test_seed_creates_entities_once(tmp_path: Path, store: EntityStore) -> None:
    for kind in ("buildings/rathaus", "heating_systems/gaskessel", "gateways/gateway-gaskessel"):
        assert (tmp_path / kind / "entity.json").is_file()
        assert (tmp_path / kind / ".env").stat().st_mode & 0o077 == 0

    building = store.find(BUILDINGS, "rathaus")
    assert building is not None
    building.update_settings({"name": "Geändert"})
    assert store.seed() is False
    assert building.read().settings.name == "Geändert"
    assert store.find(BUILDINGS, "../buildings/rathaus") is None


@pytest.mark.test_id("TC-042")
@pytest.mark.anyio
async def test_registration_uses_entity_keys_and_backend_ids(
    tmp_path: Path, store: EntityStore
) -> None:
    (tmp_path / "gateways/gateway-gaskessel/.env").write_text("BACKEND_API_KEY=eigener-key\n")
    backend = FakeBackend()
    assert await backend.sync(store).register_all() is True

    assert [path.rsplit("/", 1)[1] for path, _, _ in backend.posts] == [
        "buildings",
        *["heating-systems"] * 2,
        *["gateways"] * 2,
    ]
    building_id = list(backend.rows)[0]
    assert backend.posts[1][2]["building_id"] == building_id
    assert "night_setback" not in backend.posts[1][2]
    assert backend.posts[3][1] == "eigener-key"
    assert backend.posts[4][1] == "dev-api-key"

    # Ein Neustart legt nichts doppelt an, eine zurückgesetzte Datenbank wird neu befüllt.
    assert await backend.sync(store).register_all() is True
    assert len(backend.posts) == 5
    backend.rows.clear()
    assert await backend.sync(store).register_all() is True
    assert len(backend.posts) == 10


@pytest.mark.test_id("TC-043")
@pytest.mark.anyio
async def test_failed_registration_is_recorded_and_retryable(
    tmp_path: Path, store: EntityStore
) -> None:
    env_file = tmp_path / "heating_systems/gaskessel/.env"
    env_file.write_text("BACKEND_API_KEY=falsch\n")
    (tmp_path / "heating_systems/waermepumpe/entity.json").write_text("{kaputt")
    backend = FakeBackend()
    assert await backend.sync(store).register_all() is False

    system = store.find(HEATING_SYSTEMS, "gaskessel")
    gateway = store.find(GATEWAYS, "gateway-gaskessel")
    assert system is not None and gateway is not None
    assert "401" in (system.read().status.last_error or "")
    assert "falsch" not in (system.read().status.last_error or "")
    assert gateway.read().status.backend_id is None

    # Ein korrigierter Schlüssel gilt ohne Neustart.
    env_file.write_text("BACKEND_API_KEY=dev-api-key\n")
    await backend.sync(store).register_all()
    assert system.read().status.last_error is None
    assert gateway.read().status.backend_id is not None


@pytest.mark.test_id("TC-044")
def test_incoming_requests_need_the_key_of_the_entity(tmp_path: Path, api: TestClient) -> None:
    url = "/api/v1/buildings/rathaus"
    assert api.get(url).status_code == 401
    assert api.get(url, headers=GATEWAY_KEY).status_code == 401
    response = api.get(url, headers={"X-API-Key": "dev-client-rathaus"})
    assert response.status_code == 200
    assert response.json()["settings"]["city"] == "Alzenau"
    assert "dev-" not in response.text
    assert api.get("/api/v1/buildings/fehlt", headers=GATEWAY_KEY).status_code == 404

    # Ohne hinterlegten Schlüssel ist die Entität gesperrt.
    (tmp_path / "buildings/rathaus/.env").write_text("CLIENT_API_KEY=\n")
    assert api.get(url, headers={"X-API-Key": ""}).status_code == 401


@pytest.mark.test_id("TC-045")
def test_settings_are_validated_and_persisted(store: EntityStore, api: TestClient) -> None:
    url = "/api/v1/heating-systems/gaskessel/settings"
    headers = {"X-API-Key": "dev-client-gaskessel"}
    assert api.patch(url, headers=headers, json={"target_flow_temp_c": 52}).status_code == 200
    assert _target(store, "gaskessel") == 52
    for invalid in ({"target_flow_temp_c": 500}, {"unbekannt": 1}, {"building": "anderes"}):
        assert api.patch(url, headers=headers, json=invalid).status_code == 422
    assert _target(store, "gaskessel") == 52


@pytest.mark.test_id("TC-046")
def test_command_is_routed_to_the_related_system(store: EntityStore, api: TestClient) -> None:
    first = uuid.uuid4()
    url = f"{GATEWAY_URL}/commands"
    response = api.post(url, headers=GATEWAY_KEY, json=_command(50, first))
    assert response.json() == {
        "command_id": str(first),
        "status": "acknowledged",
        "error_message": None,
    }
    assert _target(store, "gaskessel") == 50
    assert _target(store, "waermepumpe") == 45

    # Eine wiederholte Zustellung überschreibt den neueren Sollwert nicht.
    api.post(url, headers=GATEWAY_KEY, json=_command(55))
    assert api.post(url, headers=GATEWAY_KEY, json=_command(50, first)).json() == response.json()
    assert _target(store, "gaskessel") == 55

    for invalid in (_command(500), _command(50) | {"command_type": "reboot"}):
        failed = api.post(url, headers=GATEWAY_KEY, json=invalid).json()
        assert failed["status"] == "failed"
        assert failed["error_message"]
    assert _target(store, "gaskessel") == 55


@pytest.mark.test_id("TC-047")
@pytest.mark.anyio
async def test_mqtt_command_is_routed_by_backend_id(store: EntityStore) -> None:
    published: list[tuple[str, dict[str, Any]]] = []

    class FakeMqtt(MqttClient):
        async def publish(self, topic: str, payload: bytes) -> PublishResult:
            published.append((topic, json.loads(payload)))
            return PublishResult.CONFIRMED

    mqtt_client = FakeMqtt("localhost", 1)
    backend_id = uuid.uuid4()
    gateway = store.find(GATEWAYS, "gateway-waermepumpe")
    assert gateway is not None
    gateway.update_status(backend_id=backend_id)

    payload = json.dumps(_command(40)).encode()
    topic = f"gateways/{backend_id}/commands"
    await handle_mqtt_command(store, mqtt_client, f"gateways/{uuid.uuid4()}/commands", payload)
    await handle_mqtt_command(store, mqtt_client, topic, b"{kaputt")
    assert published == []

    await handle_mqtt_command(store, mqtt_client, topic, payload)
    [(ack_topic, ack)] = published
    assert ack_topic == f"gateways/{backend_id}/commands/ack"
    assert ack["status"] == "acknowledged"
    assert _target(store, "waermepumpe") == 40
