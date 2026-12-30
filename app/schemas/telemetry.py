from datetime import UTC, datetime, timedelta

from pydantic import BaseModel, ConfigDict, Field, field_validator

# Toleranz für leicht vorgehende Gateway-Uhren.
MAX_CLOCK_SKEW = timedelta(minutes=5)


class TelemetryPayload(BaseModel):
    # Pythons JSON-Parser akzeptiert NaN und Infinity; beides würde Aggregationen verfälschen.
    model_config = ConfigDict(allow_inf_nan=False)

    timestamp: datetime
    flow_temp_c: float = Field(ge=-20.0, le=150.0)
    return_temp_c: float = Field(ge=-20.0, le=150.0)
    outdoor_temp_c: float = Field(ge=-60.0, le=70.0)
    pressure_bar: float = Field(ge=0.0, le=20.0)
    energy_kwh: float = Field(ge=0.0)
    is_active: bool

    @field_validator("timestamp")
    @classmethod
    def normalize_timestamp(cls, value: datetime) -> datetime:
        value = value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)
        # Ein Zeitstempel in der Zukunft würde last_seen_at dauerhaft vorstellen.
        if value > datetime.now(UTC) + MAX_CLOCK_SKEW:
            raise ValueError("Zeitstempel liegt in der Zukunft")
        return value
