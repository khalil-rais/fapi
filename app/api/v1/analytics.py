import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db_session
from app.repositories.analytics import AnalyticsRepository
from app.repositories.heating_system import HeatingSystemRepository
from app.schemas.analytics import (
    EfficiencyReportResponse,
    TelemetryInterval,
    TelemetrySeriesResponse,
)
from app.services.analytics import AnalyticsService

router = APIRouter(prefix="/heating-systems", tags=["analytics"])


def get_analytics_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> AnalyticsService:
    return AnalyticsService(AnalyticsRepository(session), HeatingSystemRepository(session))


def _as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _normalize_range(from_ts: datetime, to_ts: datetime) -> tuple[datetime, datetime]:
    from_ts, to_ts = _as_utc(from_ts), _as_utc(to_ts)
    if from_ts >= to_ts:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Parameter 'from' muss vor 'to' liegen.",
        )
    return from_ts, to_ts


@router.get(
    "/{system_id}/telemetry",
    response_model=TelemetrySeriesResponse,
    summary="Zeitgruppierte oder rohe Telemetrie einer Heizungsanlage abfragen",
)
async def get_telemetry_series(
    system_id: uuid.UUID,
    service: Annotated[AnalyticsService, Depends(get_analytics_service)],
    from_ts: Annotated[datetime, Query(alias="from")],
    to_ts: Annotated[datetime, Query(alias="to")],
    interval: Annotated[TelemetryInterval, Query()] = "1h",
) -> TelemetrySeriesResponse:
    from_ts, to_ts = _normalize_range(from_ts, to_ts)
    return await service.get_telemetry_series(
        heating_system_id=system_id, from_ts=from_ts, to_ts=to_ts, interval=interval
    )


@router.get(
    "/{system_id}/efficiency",
    response_model=EfficiencyReportResponse,
    summary="Effizienz- und CO₂-Bericht einer Heizungsanlage berechnen",
)
async def get_efficiency_report(
    system_id: uuid.UUID,
    service: Annotated[AnalyticsService, Depends(get_analytics_service)],
    from_ts: Annotated[datetime, Query(alias="from")],
    to_ts: Annotated[datetime, Query(alias="to")],
) -> EfficiencyReportResponse:
    from_ts, to_ts = _normalize_range(from_ts, to_ts)
    return await service.get_efficiency_report(
        heating_system_id=system_id, from_ts=from_ts, to_ts=to_ts
    )
