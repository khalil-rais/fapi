from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.api.v1 import alerts, analytics, buildings, commands, gateways, heating_systems
from app.core.security import require_api_key

router = APIRouter(
    prefix="/api/v1",
    dependencies=[Depends(require_api_key)],
)

router.include_router(buildings.router)
router.include_router(heating_systems.router)
router.include_router(gateways.router)
router.include_router(analytics.router)
router.include_router(alerts.router)
router.include_router(commands.router)


class ApiMetaResponse(BaseModel):
    service: str = "ThermoPilot"
    api_version: str = "v1"


@router.get("/meta", tags=["meta"], summary="Basis-Metadaten der versionierten API")
async def api_meta() -> ApiMetaResponse:
    return ApiMetaResponse()
