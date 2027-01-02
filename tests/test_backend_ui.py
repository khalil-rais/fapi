from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


@pytest.mark.test_id("TC-065")
def test_ui_is_served_without_changing_the_api(tmp_path: Path) -> None:
    (tmp_path / "index.html").write_text("<title>UI</title>")
    client = TestClient(create_app(Settings(ui_dir=tmp_path)))
    # Der Aufruf ohne Pfad führt zur Oberfläche.
    response = client.get("/")
    assert response.url.path == "/ui/"
    assert "<title>UI</title>" in response.text
    assert client.get("/ui/../pyproject.toml").status_code == 404

    assert client.get("/health").status_code == 200
    assert client.get("/docs").status_code == 200
    assert client.get("/api/v1/meta").status_code == 401
    assert "/ui/" not in client.get("/openapi.json").json()["paths"]

    # Ohne Build, z. B. in der lokalen Entwicklung, gibt es nur die API.
    without_build = TestClient(create_app(Settings(ui_dir=tmp_path / "fehlt")))
    assert without_build.get("/").status_code == 404
    assert without_build.get("/health").status_code == 200
