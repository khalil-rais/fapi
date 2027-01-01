import asyncio

import pytest
from fastapi.testclient import TestClient

from app.api.health import get_health_service
from app.main import create_app
from app.services.health import HealthService


class FakeDatabase:
    def __init__(self, error: Exception | None = None, delay: float = 0) -> None:
        self._error = error
        self._delay = delay

    async def ping(self) -> None:
        await asyncio.sleep(self._delay)
        if self._error:
            raise self._error


class FakeMqtt:
    def __init__(self, connected: bool = True) -> None:
        self._connected = connected

    def is_connected(self) -> bool:
        return self._connected


def make_client(database: FakeDatabase, mqtt: FakeMqtt) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_health_service] = lambda: HealthService(
        database, mqtt, timeout=0.05
    )
    # Ohne Context-Manager läuft der Lifespan nicht: keine echten Verbindungen im Unit-Test.
    return TestClient(app)


@pytest.mark.test_id("TC-001")
def test_health_is_independent_of_dependencies() -> None:
    client = make_client(FakeDatabase(OSError("down")), FakeMqtt(connected=False))
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.test_id("TC-002")
def test_ready_when_all_dependencies_are_available() -> None:
    response = make_client(FakeDatabase(), FakeMqtt()).get("/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready", "checks": {"database": "ok", "mqtt": "ok"}}


@pytest.mark.test_id("TC-003")
@pytest.mark.parametrize(
    ("database", "mqtt", "checks"),
    [
        (FakeDatabase(OSError("down")), FakeMqtt(), {"database": "unavailable", "mqtt": "ok"}),
        (FakeDatabase(delay=5), FakeMqtt(), {"database": "unavailable", "mqtt": "ok"}),
        (FakeDatabase(), FakeMqtt(False), {"database": "ok", "mqtt": "unavailable"}),
    ],
    ids=["database-error", "database-timeout", "mqtt-disconnected"],
)
def test_not_ready_when_a_dependency_is_missing(
    database: FakeDatabase, mqtt: FakeMqtt, checks: dict[str, str]
) -> None:
    response = make_client(database, mqtt).get("/ready")
    assert response.status_code == 503
    assert response.json() == {"status": "not_ready", "checks": checks}
