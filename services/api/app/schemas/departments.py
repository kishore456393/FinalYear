from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class LocationName(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    name: str = Field(min_length=1, max_length=100)


class AreaView(LocationName):
    id: UUID
    department_id: UUID


class DepartmentView(LocationName):
    is_default: bool
    can_create_department: bool
    id: UUID
    areas: list[AreaView]


class MoveCamera(BaseModel):
    model_config = ConfigDict(extra="forbid")
    area_id: UUID


class DepartmentCameraStatus(BaseModel):
    camera_id: UUID
    status: str


class DepartmentStatus(BaseModel):
    department_id: UUID
    cameras: list[DepartmentCameraStatus]
