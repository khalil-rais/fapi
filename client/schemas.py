import uuid
from datetime import datetime
from typing import Annotated, Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, SecretStr, model_validator

FlowTemperature = Annotated[float, Field(ge=20, le=120)]
LocalTime = Annotated[str, Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")]


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class BuildingSettings(_StrictModel):
    name: str = Field(min_length=1, max_length=200)
    address: str = Field(min_length=1, max_length=300)
    city: str = Field(min_length=1, max_length=120)
    postal_code: str = Field(min_length=1, max_length=20)


class NightSetback(_StrictModel):
    enabled: bool
    start_time: LocalTime | None = None
    end_time: LocalTime | None = None
    reduction_k: float | None = Field(default=None, gt=0, le=30)

    @model_validator(mode="after")
    def check_schedule(self) -> Self:
        if self.enabled and None in (self.start_time, self.end_time, self.reduction_k):
            raise ValueError("start_time, end_time und reduction_k sind zum Aktivieren nötig")
        return self


class HeatingSystemSettings(_StrictModel):
    building: str = Field(description="Ordnername des Gebäudes")
    name: str = Field(min_length=1, max_length=200)
    system_type: Literal["gas", "heat_pump", "district_heating", "hybrid"]
    nominal_power_kw: float = Field(gt=0)
    location: str | None = Field(default=None, max_length=200)
    target_flow_temp_c: FlowTemperature | None = None
    night_setback: NightSetback | None = None


class GatewaySettings(_StrictModel):
    heating_system: str = Field(description="Ordnername der Heizungsanlage")
    serial_number: str = Field(min_length=1, max_length=100)
    firmware_version: str = Field(min_length=1, max_length=50)


class CommandMessage(BaseModel):
    """Befehl des Backends, gleiches Format über HTTP und MQTT."""

    command_id: uuid.UUID
    command_type: str
    parameters: dict[str, Any]
    issued_at: datetime


class FlowTemperatureParameters(_StrictModel):
    target_flow_temp_c: FlowTemperature


class CommandAck(BaseModel):
    command_id: uuid.UUID
    status: Literal["acknowledged", "failed"]
    error_message: str | None = None


class EntityStatus(BaseModel):
    backend_id: uuid.UUID | None = None
    last_sync_at: datetime | None = None
    last_error: str | None = None


class GatewayStatus(EntityStatus):
    # Letzte Antworten, damit mehrfach zugestellte Befehle nicht erneut ausgeführt werden.
    processed_commands: dict[uuid.UUID, CommandAck] = Field(default_factory=dict)


class EntityRead[S: BaseModel, T: EntityStatus](BaseModel):
    name: str
    settings: S
    status: T


class EntityKeys(BaseModel):
    backend_api_key: SecretStr = SecretStr("")
    client_api_key: SecretStr = SecretStr("")
