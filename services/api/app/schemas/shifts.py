from datetime import datetime
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, model_validator


class ShiftInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    station_id: UUID
    employee_id: UUID
    starts_at: AwareDatetime
    ends_at: AwareDatetime

    @model_validator(mode="after")
    def interval(self) -> "ShiftInput":
        if self.starts_at >= self.ends_at:
            raise ValueError("Invalid interval")
        return self


class ShiftView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    station_id: UUID
    employee_id: UUID
    starts_at: datetime
    ends_at: datetime
