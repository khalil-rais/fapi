import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.config import Settings
from app.main import create_app
from app.models.building import Building


@pytest.mark.test_id("TC-015")
@pytest.mark.anyio
async def test_assets_crud_against_timescaledb() -> None:
    """Integrationstest gegen die laufende TimescaleDB (wird übersprungen, falls DB offline)."""
    settings = Settings()
    engine = create_async_engine(settings.database_url)
    try:
        async with engine.connect():
            pass
    except Exception:
        await engine.dispose()
        pytest.skip("TimescaleDB ist lokal nicht erreichbar.")

    headers = {"X-API-Key": settings.api_key.get_secret_value()}
    created_building_id: uuid.UUID | None = None

    try:
        with TestClient(create_app(settings)) as client:
            b_resp = client.post(
                "/api/v1/buildings",
                headers=headers,
                json={
                    "name": "Integrationstest-Gebäude",
                    "address": "Testweg 1",
                    "city": "Alzenau",
                    "postal_code": "63755",
                },
            )
            assert b_resp.status_code == 201
            created_building_id = uuid.UUID(b_resp.json()["id"])

            s_resp = client.post(
                "/api/v1/heating-systems",
                headers=headers,
                json={
                    "building_id": str(created_building_id),
                    "name": "Hybridanlage 1",
                    "system_type": "hybrid",
                    "nominal_power_kw": 150.0,
                    "location": "Keller",
                    "target_flow_temp_c": 58.0,
                },
            )
            assert s_resp.status_code == 201
            system_id = s_resp.json()["id"]

            serial = f"GW-IT-{uuid.uuid4().hex[:8]}"
            g_resp = client.post(
                "/api/v1/gateways",
                headers=headers,
                json={
                    "heating_system_id": system_id,
                    "serial_number": serial,
                    "firmware_version": "2.0.0",
                },
            )
            assert g_resp.status_code == 201

            list_resp = client.get(
                f"/api/v1/gateways?heating_system_id={system_id}&status=offline",
                headers=headers,
            )
            assert list_resp.status_code == 200
            assert list_resp.json()["total"] == 1
            assert list_resp.json()["items"][0]["serial_number"] == serial
    finally:
        if created_building_id is not None:
            async with engine.begin() as conn:
                await conn.execute(delete(Building).where(Building.id == created_building_id))
        await engine.dispose()
