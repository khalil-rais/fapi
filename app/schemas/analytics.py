import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel

TelemetryInterval = Literal["raw", "5m", "1h", "1d"]


class TelemetryBucket(BaseModel):
    bucket: datetime
    avg_flow_temp_c: float
    avg_return_temp_c: float
    avg_outdoor_temp_c: float
    avg_pressure_bar: float
    total_energy_kwh: float
    active_ratio: float
    sample_count: int


class TelemetrySeriesResponse(BaseModel):
    heating_system_id: uuid.UUID
    interval: TelemetryInterval
    from_ts: datetime
    to_ts: datetime
    points: list[TelemetryBucket]


class EfficiencyReportResponse(BaseModel):
    heating_system_id: uuid.UUID
    system_type: str
    from_ts: datetime
    to_ts: datetime
    sample_count: int
    avg_delta_t_c: float | None
    runtime_hours: float
    total_energy_kwh: float
    emission_factor_kg_per_kwh: float
    estimated_co2_kg: float
