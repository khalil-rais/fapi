import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import SystemType


class HeatingSystemCreate(BaseModel):
    building_id: uuid.UUID
    name: str = Field(min_length=1, max_length=200)
    system_type: SystemType
    nominal_power_kw: float = Field(gt=0)
    location: str | None = Field(default=None, max_length=200)
    target_flow_temp_c: float | None = Field(default=None, ge=20, le=120)


class HeatingSystemUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    system_type: SystemType | None = None
    nominal_power_kw: float | None = Field(default=None, gt=0)
    location: str | None = Field(default=None, max_length=200)
    target_flow_temp_c: float | None = Field(default=None, ge=20, le=120)
    is_archived: bool | None = None


class HeatingSystemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    building_id: uuid.UUID
    name: str
    system_type: SystemType
    nominal_power_kw: float
    location: str | None
    target_flow_temp_c: float | None
    is_archived: bool
    created_at: datetime
    updated_at: datetime
