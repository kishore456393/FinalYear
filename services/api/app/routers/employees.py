from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Request

from app.core.workspace import Config, Database, Manager, audit, read_image
from app.repositories.employees import directory
from app.schemas.employees import (
    CaptureResult,
    EmployeeCreate,
    EmployeeUpdate,
    EmployeeView,
    IdentityResult,
    Pose,
)
from app.services.employees import (
    enroll,
    identify,
    refresh_worker_templates,
    remove_capture,
    remove_employee,
    save_employee,
)

router = APIRouter(prefix="/employees")


@router.get("")
async def employees(db: Database, manager: Manager) -> list[EmployeeView]:
    audit(db, manager, "employee.list")
    return await directory(db, manager.org_id)


@router.post("", status_code=201)
async def create(data: EmployeeCreate, db: Database, manager: Manager) -> EmployeeView:
    return await save_employee(db, manager, data)


@router.patch("/{key}")
async def update(
    key: UUID,
    data: EmployeeUpdate,
    db: Database,
    manager: Manager,
    config: Config,
    background: BackgroundTasks,
) -> EmployeeView:
    result = await save_employee(db, manager, data, key)
    background.add_task(refresh_worker_templates, config, manager.org_id)
    return result


@router.delete("/{key}", status_code=204)
async def remove(
    key: UUID,
    db: Database,
    manager: Manager,
    config: Config,
    background: BackgroundTasks,
) -> None:
    await remove_employee(db, manager, key)
    background.add_task(refresh_worker_templates, config, manager.org_id)


@router.post("/{key}/enroll/{pose}")
async def capture(
    key: UUID,
    pose: Pose,
    request: Request,
    background: BackgroundTasks,
    db: Database,
    manager: Manager,
    config: Config,
) -> CaptureResult:
    result = await enroll(
        db, manager, config, key, pose, await read_image(request, config)
    )
    background.add_task(refresh_worker_templates, config, manager.org_id)
    return result


@router.delete("/{key}/enroll/{pose}", status_code=204)
async def delete_capture(
    key: UUID,
    pose: Pose,
    db: Database,
    manager: Manager,
    config: Config,
    background: BackgroundTasks,
) -> None:
    await remove_capture(db, manager, key, pose)
    background.add_task(refresh_worker_templates, config, manager.org_id)


@router.post("/identify")
async def test_identity(
    request: Request, db: Database, manager: Manager, config: Config
) -> IdentityResult:
    return await identify(db, manager, config, await read_image(request, config))
