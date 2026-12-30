from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request, Response, status
from pydantic import BaseModel

from app.services.health import HealthService

router = APIRouter(tags=["observability"])

CheckResult = Literal["ok", "unavailable"]


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"


class ReadinessChecks(BaseModel):
    database: CheckResult
    mqtt: CheckResult


class ReadinessResponse(BaseModel):
    status: Literal["ready", "not_ready"]
    checks: ReadinessChecks


def get_health_service(request: Request) -> HealthService:
    service: HealthService = request.app.state.health_service
    return service


def _result(ok: bool) -> CheckResult:
    return "ok" if ok else "unavailable"


@router.get("/health", summary="Liveness: Der Prozess antwortet")
async def health() -> HealthResponse:
    return HealthResponse()


@router.get(
    "/ready",
    summary="Readiness: Datenbank und MQTT-Broker sind erreichbar",
    responses={status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ReadinessResponse}},
)
async def ready(
    response: Response, service: Annotated[HealthService, Depends(get_health_service)]
) -> ReadinessResponse:
    readiness = await service.check_readiness()
    if not readiness.ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return ReadinessResponse(
        status="ready" if readiness.ready else "not_ready",
        checks=ReadinessChecks(database=_result(readiness.database), mqtt=_result(readiness.mqtt)),
    )
