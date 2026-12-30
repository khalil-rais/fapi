import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db_session
from app.models.enums import AlertSeverity, AlertStatus
from app.repositories.alert import AlertRepository
from app.schemas.alert import AlertRead
from app.schemas.common import PaginatedResponse
from app.services.alert import AlertService

router = APIRouter(prefix="/alerts", tags=["alerts"])


def get_alert_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> AlertService:
    return AlertService(AlertRepository(session))


@router.get("", summary="Alarme auflisten (mit Filter und Paginierung)")
async def list_alerts(
    service: Annotated[AlertService, Depends(get_alert_service)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    heating_system_id: Annotated[uuid.UUID | None, Query()] = None,
    alert_status: Annotated[AlertStatus | None, Query(alias="status")] = None,
    severity: Annotated[AlertSeverity | None, Query()] = None,
) -> PaginatedResponse[AlertRead]:
    items, total = await service.list(
        limit=limit,
        offset=offset,
        heating_system_id=heating_system_id,
        status=alert_status,
        severity=severity,
    )
    return PaginatedResponse(
        items=[AlertRead.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{alert_id}", summary="Alarm abrufen")
async def get_alert(
    alert_id: uuid.UUID,
    service: Annotated[AlertService, Depends(get_alert_service)],
) -> AlertRead:
    return AlertRead.model_validate(await service.get(alert_id))


@router.post("/{alert_id}/acknowledge", summary="Alarm bestätigen")
async def acknowledge_alert(
    alert_id: uuid.UUID,
    service: Annotated[AlertService, Depends(get_alert_service)],
) -> AlertRead:
    return AlertRead.model_validate(await service.acknowledge(alert_id))
