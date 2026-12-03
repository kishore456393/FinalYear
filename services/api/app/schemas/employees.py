from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, FiniteFloat

Pose = Literal["front", "left", "right", "up", "down"]


class EmployeeFields(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    code: str = Field(min_length=1, max_length=40)
    name: str = Field(min_length=1, max_length=120)
    department: str = Field(default="", max_length=100)


class EmployeeCreate(EmployeeFields):
    consent: Literal[True]


class EmployeeUpdate(EmployeeFields):
    is_active: bool
    consent: bool


class CaptureResult(BaseModel):
    pose: Pose
    quality: float


class EmployeeView(EmployeeFields):
    id: UUID
    is_active: bool
    consent: bool
    poses: list[Pose]
    captures: list[CaptureResult]


class Embedding(BaseModel):
    face_count: Literal[1]
    quality: float = Field(ge=0, le=1)
    embedding: list[FiniteFloat] = Field(min_length=512, max_length=512)


class IdentityResult(BaseModel):
    employee_id: UUID | None
    name: str
    similarity: float = Field(ge=-1, le=1)
