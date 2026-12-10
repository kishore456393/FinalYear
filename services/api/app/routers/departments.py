from typing import Literal
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks

from app.core.workspace import Config, Manager, ManagerDatabase
from app.schemas.departments import (
    AreaView,
    DepartmentStatus,
    DepartmentView,
    LocationName,
    MoveCamera,
)
from app.schemas.shifts import ShiftInput, ShiftView
from app.services import departments as service
from app.services import shifts
from app.services.cameras import control_department
from app.services.employees import refresh_worker_templates

router = APIRouter()


@router.get("/departments")
async def tree(
    db: ManagerDatabase, m: Manager, include_archived: bool = False
) -> list[DepartmentView]:
    return await service.tree(db, m.org_id, include_archived=include_archived)


@router.post("/departments", status_code=201)
async def create(data: LocationName, db: ManagerDatabase, m: Manager) -> DepartmentView:
    return await service.save_department(db, m, data.name)


@router.patch("/departments/{key}")
async def rename(
    key: UUID, data: LocationName, db: ManagerDatabase, m: Manager
) -> DepartmentView:
    return await service.save_department(db, m, data.name, key)


@router.delete("/departments/{key}", status_code=204)
async def delete(
    key: UUID,
    db: ManagerDatabase,
    m: Manager,
    config: Config,
    background: BackgroundTasks,
    move_to: UUID | None = None,
) -> None:
    await service.archive_department(db, m, key, move_to)
    if move_to is not None:
        background.add_task(refresh_worker_templates, config, m.org_id)


@router.post("/departments/{key}/areas", status_code=201)
async def add_area(
    key: UUID, data: LocationName, db: ManagerDatabase, m: Manager
) -> AreaView:
    return await service.save_area(db, m, data.name, parent=key)


@router.patch("/areas/{key}")
async def rename_area(
    key: UUID, data: LocationName, db: ManagerDatabase, m: Manager
) -> AreaView:
    return await service.save_area(db, m, data.name, key=key)


@router.delete("/areas/{key}", status_code=204)
async def delete_area(key: UUID, db: ManagerDatabase, m: Manager) -> None:
    await service.remove_area(db, m, key)


@router.patch("/cameras/{key}/area", status_code=204)
async def move(key: UUID, data: MoveCamera, db: ManagerDatabase, m: Manager) -> None:
    await service.move(db, m, key, data.area_id)


@router.get("/departments/{key}/roster")
async def roster(key: UUID, db: ManagerDatabase, m: Manager) -> list[ShiftView]:
    return await shifts.listing(db, m, key)


@router.post("/departments/{key}/roster", status_code=201)
async def assign(
    key: UUID, data: ShiftInput, db: ManagerDatabase, m: Manager
) -> ShiftView:
    return await shifts.save(db, m, key, data)


@router.delete("/departments/{key}/roster/{shift}", status_code=204)
async def unassign(key: UUID, shift: UUID, db: ManagerDatabase, m: Manager) -> None:
    await shifts.remove(db, m, key, shift)


@router.post("/departments/{key}/{action}")
async def control(
    key: UUID,
    action: Literal["start", "stop"],
    db: ManagerDatabase,
    m: Manager,
    c: Config,
) -> DepartmentStatus:
    return await control_department(db, m, c, key, action)
