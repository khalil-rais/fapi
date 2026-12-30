from datetime import UTC, datetime

from pydantic import BaseModel, Field, field_validator


class TelemetryPayload(BaseModel):
    timestamp: datetime
    flow_temp_c: float = Field(ge=-20.0, le=150.0)
    return_temp_c: float = Field(ge=-20.0, le=150.0)
    outdoor_temp_c: float = Field(ge=-60.0, le=70.0)
    pressure_bar: float = Field(ge=0.0, le=20.0)
    energy_kwh: float = Field(ge=0.0)
    is_active: bool

    @field_validator("timestamp")
    @classmethod
    def ensure_utc(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)
