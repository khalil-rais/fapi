import uuid
from datetime import datetime
from typing import Annotated, Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.enums import CommandStatus, CommandType

LocalTime = Annotated[str, Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$", examples=["22:00"])]


class _StrictModel(BaseModel):
    # Tippfehler in Parametern sollen auffallen, statt still ignoriert zu werden.
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class FlowTemperatureParameters(_StrictModel):
    target_flow_temp_c: float = Field(ge=20, le=120)


class NightSetbackParameters(_StrictModel):
    """Uhrzeiten gelten in der Ortszeit der Anlage."""

    enabled: bool
    start_time: LocalTime | None = None
    end_time: LocalTime | None = None
    reduction_k: float | None = Field(default=None, gt=0, le=30)

    @model_validator(mode="after")
    def check_schedule(self) -> Self:
        schedule = (self.start_time, self.end_time, self.reduction_k)
        if self.enabled and None in schedule:
            raise ValueError("start_time, end_time und reduction_k sind zum Aktivieren nötig")
        if not self.enabled and schedule != (None, None, None):
            raise ValueError("Beim Deaktivieren sind keine weiteren Parameter erlaubt")
        if self.enabled and self.start_time == self.end_time:
            raise ValueError("start_time und end_time müssen sich unterscheiden")
        return self


class _CommandCreateBase(_StrictModel):
    gateway_id: uuid.UUID | None = Field(
        default=None, description="Nur nötig, wenn die Anlage mehrere Gateways hat"
    )
    issued_by: str = Field(
        min_length=1, max_length=120, description="Auslöser für das Audit-Log (Person oder Regel)"
    )


class FlowTemperatureCommand(_CommandCreateBase):
    command_type: Literal[CommandType.SET_FLOW_TEMPERATURE]
    parameters: FlowTemperatureParameters


class NightSetbackCommand(_CommandCreateBase):
    command_type: Literal[CommandType.SET_NIGHT_SETBACK]
    parameters: NightSetbackParameters


CommandCreate = Annotated[
    FlowTemperatureCommand | NightSetbackCommand, Field(discriminator="command_type")
]


class CommandRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    heating_system_id: uuid.UUID
    gateway_id: uuid.UUID
    command_type: CommandType
    parameters: dict[str, Any] = Field(validation_alias="payload")
    status: CommandStatus
    issued_by: str | None
    created_at: datetime
    sent_at: datetime | None
    acknowledged_at: datetime | None = Field(
        description="Zeitpunkt der Gateway-Antwort, auch bei einer Ablehnung"
    )
    error_message: str | None


class CommandMessage(BaseModel):
    """Nachricht an das Gateway."""

    command_id: uuid.UUID
    command_type: CommandType
    parameters: dict[str, Any]
    issued_at: datetime


class CommandAck(BaseModel):
    """Antwort des Gateways."""

    command_id: uuid.UUID
    status: Literal[CommandStatus.ACKNOWLEDGED, CommandStatus.FAILED]
    error_message: str | None = Field(default=None, max_length=1000)
