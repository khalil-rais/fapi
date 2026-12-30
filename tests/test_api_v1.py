import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.core.config import Settings
from app.main import create_app


def _make_client(api_key: str = "test-secret-key") -> TestClient:
    settings = Settings(api_key=SecretStr(api_key))
    return TestClient(create_app(settings))


@pytest.mark.test_id("TC-006")
def test_v1_rejects_missing_api_key() -> None:
    response = _make_client().get("/api/v1/meta")
    assert response.status_code == 401


@pytest.mark.test_id("TC-007")
def test_v1_rejects_invalid_api_key() -> None:
    response = _make_client().get("/api/v1/meta", headers={"X-API-Key": "wrong-key"})
    assert response.status_code == 401


@pytest.mark.test_id("TC-008")
def test_v1_rejects_non_ascii_api_key() -> None:
    response = _make_client().get("/api/v1/meta", headers={b"X-API-Key": "schlüssel".encode()})
    assert response.status_code == 401


@pytest.mark.test_id("TC-009")
def test_v1_accepts_valid_api_key() -> None:
    response = _make_client().get("/api/v1/meta", headers={"X-API-Key": "test-secret-key"})
    assert response.status_code == 200
    assert response.json() == {"service": "ThermoPilot", "api_version": "v1"}


@pytest.mark.test_id("TC-010")
def test_openapi_docs_and_schema_are_available() -> None:
    client = _make_client()
    docs = client.get("/docs")
    assert docs.status_code == 200

    schema = client.get("/openapi.json").json()
    assert schema["info"]["title"] == "ThermoPilot API"
    assert "/api/v1/meta" in schema["paths"]
    assert "APIKeyHeader" in schema["components"]["securitySchemes"]
