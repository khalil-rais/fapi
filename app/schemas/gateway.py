import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import GatewayStatus


class GatewayCreate(BaseModel):
    heating_system_id: uuid.UUID
    serial_number: str = Field(min_length=1, max_length=100)
    firmware_version: str = Field(min_length=1, max_length=50)
    status: GatewayStatus = GatewayStatus.OFFLINE


class GatewayUpdate(BaseModel):
    heating_system_id: uuid.UUID | None = None
    firmware_version: str | None = Field(default=None, min_length=1, max_length=50)
    status: GatewayStatus | None = None
    last_seen_at: datetime | None = None


class GatewayRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    heating_system_id: uuid.UUID
    serial_number: str
    status: GatewayStatus
    firmware_version: str
    last_seen_at: datetime | None
    is_archived: bool
    created_at: datetime
    updated_at: datetime
