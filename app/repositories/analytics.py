import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.analytics import TelemetryBucket, TelemetryInterval

INTERVAL_TO_TIMEDELTA: dict[str, timedelta] = {
    "5m": timedelta(minutes=5),
    "1h": timedelta(hours=1),
    "1d": timedelta(days=1),
}

# Größere Lücken gelten als Datenausfall und zählen nicht zur Laufzeit.
MAX_SAMPLE_GAP = timedelta(minutes=15)


@dataclass(frozen=True)
class EfficiencyAggregates:
    sample_count: int
    runtime_hours: float
    avg_delta_t_c: float | None
    total_energy_kwh: float


class AnalyticsRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_telemetry_series(
        self,
        *,
        heating_system_id: uuid.UUID,
        from_ts: datetime,
        to_ts: datetime,
        interval: TelemetryInterval,
    ) -> list[TelemetryBucket]:
        if interval == "raw":
            stmt = text(
                """
                SELECT
                    timestamp AS bucket,
                    flow_temp_c AS avg_flow_temp_c,
                    return_temp_c AS avg_return_temp_c,
                    outdoor_temp_c AS avg_outdoor_temp_c,
                    pressure_bar AS avg_pressure_bar,
                    energy_kwh AS total_energy_kwh,
                    CASE WHEN is_active THEN 1.0 ELSE 0.0 END AS active_ratio,
                    1 AS sample_count
                FROM telemetry
                WHERE heating_system_id = :system_id
                  AND timestamp >= :from_ts
                  AND timestamp < :to_ts
                ORDER BY timestamp ASC
                """
            )
            params: dict[str, object] = {
                "system_id": heating_system_id,
                "from_ts": from_ts,
                "to_ts": to_ts,
            }
        else:
            stmt = text(
                """
                SELECT
                    time_bucket(:bucket_interval, timestamp) AS bucket,
                    AVG(flow_temp_c) AS avg_flow_temp_c,
                    AVG(return_temp_c) AS avg_return_temp_c,
                    AVG(outdoor_temp_c) AS avg_outdoor_temp_c,
                    AVG(pressure_bar) AS avg_pressure_bar,
                    SUM(energy_kwh) AS total_energy_kwh,
                    AVG(CASE WHEN is_active THEN 1.0 ELSE 0.0 END) AS active_ratio,
                    COUNT(*) AS sample_count
                FROM telemetry
                WHERE heating_system_id = :system_id
                  AND timestamp >= :from_ts
                  AND timestamp < :to_ts
                GROUP BY bucket
                ORDER BY bucket ASC
                """
            )
            params = {
                "bucket_interval": INTERVAL_TO_TIMEDELTA[interval],
                "system_id": heating_system_id,
                "from_ts": from_ts,
                "to_ts": to_ts,
            }

        rows = (await self._session.execute(stmt, params)).mappings().all()
        return [
            TelemetryBucket(
                bucket=row["bucket"],
                avg_flow_temp_c=round(float(row["avg_flow_temp_c"]), 2),
                avg_return_temp_c=round(float(row["avg_return_temp_c"]), 2),
                avg_outdoor_temp_c=round(float(row["avg_outdoor_temp_c"]), 2),
                avg_pressure_bar=round(float(row["avg_pressure_bar"]), 2),
                total_energy_kwh=round(float(row["total_energy_kwh"]), 3),
                active_ratio=round(float(row["active_ratio"]), 4),
                sample_count=int(row["sample_count"]),
            )
            for row in rows
        ]

    async def get_efficiency_aggregates(
        self,
        *,
        heating_system_id: uuid.UUID,
        from_ts: datetime,
        to_ts: datetime,
    ) -> EfficiencyAggregates:
        stmt = text(
            """
            WITH samples AS (
                -- Jeder Messwert gilt bis zum nächsten, auch wenn dieser hinter to_ts liegt.
                SELECT *, LEAD(timestamp) OVER (ORDER BY timestamp) AS next_timestamp
                FROM telemetry
                WHERE heating_system_id = :system_id
                  AND timestamp >= :from_ts
                  AND timestamp < :lookahead_ts
            )
            SELECT
                COUNT(*) AS sample_count,
                COALESCE(
                    EXTRACT(EPOCH FROM SUM(LEAST(next_timestamp, :to_ts) - timestamp) FILTER (
                        WHERE is_active AND next_timestamp - timestamp <= :max_gap
                    )) / 3600.0,
                    0.0
                ) AS runtime_hours,
                AVG(flow_temp_c - return_temp_c) AS avg_delta_t_c,
                COALESCE(SUM(energy_kwh), 0.0) AS total_energy_kwh
            FROM samples
            WHERE timestamp < :to_ts
            """
        )
        row = (
            (
                await self._session.execute(
                    stmt,
                    {
                        "system_id": heating_system_id,
                        "from_ts": from_ts,
                        "to_ts": to_ts,
                        "lookahead_ts": to_ts + MAX_SAMPLE_GAP,
                        "max_gap": MAX_SAMPLE_GAP,
                    },
                )
            )
            .mappings()
            .one()
        )
        avg_dt = row["avg_delta_t_c"]
        return EfficiencyAggregates(
            sample_count=int(row["sample_count"]),
            runtime_hours=float(row["runtime_hours"]),
            avg_delta_t_c=float(avg_dt) if avg_dt is not None else None,
            total_energy_kwh=float(row["total_energy_kwh"]),
        )
