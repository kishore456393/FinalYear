from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.workspace import audit
from app.models import Area, Camera, Department, Employee
from app.repositories.cameras import get_camera
from app.repositories.scope import (
    require_department,
    require_site,
    scope,
    visible_areas,
)
from app.schemas.departments import AreaView, DepartmentView
from app.services.auth import ManagerIdentity


async def tree(
    db: AsyncSession, org: UUID, *, include_archived: bool = False
) -> list[DepartmentView]:
    query = select(Department).where(Department.org_id == org).order_by(Department.name)
    if not include_archived:
        query = query.where(Department.archived.is_(False))
    allowed = scope(db)
    if allowed is not None:
        query = query.where(Department.id.in_(allowed))
    groups = {
        d.id: DepartmentView(
            id=d.id,
            name=d.name,
            areas=[],
            is_default=d.id == org,
            can_create_department=allowed is None,
        )
        for d in await db.scalars(query)
    }
    rooms = (
        select(Area)
        .where(Area.org_id == org, Area.department_id.in_(groups))
        .order_by(Area.name)
    )
    for a in await db.scalars(rooms):
        groups[a.department_id].areas.append(
            AreaView.model_validate(a, from_attributes=True)
        )
    return list(groups.values())


async def department(db: AsyncSession, org: UUID, key: UUID) -> Department:
    require_department(db, key)
    row = await db.get(Department, (org, key), with_for_update=True)
    if row is None or row.archived:
        raise HTTPException(404, "Department not found.")
    return row


async def area(db: AsyncSession, org: UUID, key: UUID) -> Area:
    row = await db.scalar(
        select(Area)
        .join(
            Department,
            (Department.org_id == Area.org_id) & (Department.id == Area.department_id),
        )
        .where(
            Area.org_id == org,
            Area.id == key,
            Area.id.in_(visible_areas(db, org)),
            Department.archived.is_(False),
        )
        .with_for_update()
    )
    if row is None:
        raise HTTPException(404, "Area not found.")
    return row


async def flush(db: AsyncSession) -> None:
    try:
        await db.flush()
    except IntegrityError:
        raise HTTPException(
            409, "Name already in use or location still referenced."
        ) from None


async def save_department(
    db: AsyncSession, m: ManagerIdentity, name: str, key: UUID | None = None
) -> DepartmentView:
    if key is None:
        require_site(db)
        row = Department(org_id=m.org_id, name=name)
        db.add(row)
    else:
        row = await department(db, m.org_id, key)
        protect_default(m.org_id, row.id)
        row.name = name
    await flush(db)
    if key is not None:
        await db.execute(
            update(Employee)
            .where(Employee.org_id == m.org_id, Employee.department_id == key)
            .values(department=name)
        )
    audit(db, m, "department.save", row.id)
    return next(d for d in await tree(db, m.org_id) if d.id == row.id)


def protect_default(org: UUID, key: UUID) -> None:
    if key == org:
        raise HTTPException(409, "The default location is reserved.")


async def save_area(
    db: AsyncSession,
    m: ManagerIdentity,
    name: str,
    parent: UUID | None = None,
    key: UUID | None = None,
) -> AreaView:
    if key is None and parent is not None:
        await department(db, m.org_id, parent)
        row = Area(org_id=m.org_id, department_id=parent, name=name)
        db.add(row)
    elif key is not None:
        row = await area(db, m.org_id, key)
        protect_default(m.org_id, row.id)
        row.name = name
    else:
        raise ValueError("Location required")
    await flush(db)
    audit(db, m, "area.save", row.id)
    return AreaView.model_validate(row, from_attributes=True)


async def remove_area(db: AsyncSession, m: ManagerIdentity, key: UUID) -> None:
    row = await area(db, m.org_id, key)
    protect_default(m.org_id, row.id)
    await db.delete(row)
    await flush(db)
    audit(db, m, "area.delete", key)


async def archive_department(
    db: AsyncSession, m: ManagerIdentity, key: UUID, move_to: UUID | None
) -> None:
    if move_to == key:
        raise HTTPException(422, "Choose a different department.")
    keys = sorted((key, move_to)) if move_to is not None else [key]
    locked = {item: await department(db, m.org_id, item) for item in keys}
    protect_default(m.org_id, key)

    cameras = (
        select(Camera)
        .join(Area, (Area.org_id == Camera.org_id) & (Area.id == Camera.area_id))
        .where(
            Camera.org_id == m.org_id,
            Area.department_id == key,
            Camera.is_active.is_(True),
        )
    )
    employee_scope = (Employee.org_id == m.org_id, Employee.department_id == key)
    employees = select(Employee.id).where(*employee_scope)
    if move_to is None:
        if await db.scalar(select(cameras.exists() | employees.exists())):
            raise HTTPException(
                409,
                "Choose a destination to move this department's cameras and employees.",
            )
    else:
        target = locked[move_to]
        assigned = list(
            await db.scalars(cameras.order_by(Camera.id).with_for_update(of=Camera))
        )
        if any(camera.last_status not in ("offline", "stopped") for camera in assigned):
            raise HTTPException(409, "Stop this department before moving its cameras.")
        if assigned:
            area_id = await db.scalar(
                select(Area.id)
                .where(Area.org_id == m.org_id, Area.department_id == target.id)
                .order_by((Area.name == "Main").desc(), Area.name)
                .limit(1)
            )
            if area_id is None:
                area_id = (await save_area(db, m, "Main", parent=target.id)).id
            for camera in assigned:
                camera.area_id = area_id
                audit(db, m, "camera.move", camera.id)
        await db.execute(
            update(Employee)
            .where(*employee_scope)
            .values(department_id=target.id, department=target.name)
        )
        audit(db, m, "department.transfer", target.id)
    locked[key].archived = True
    audit(db, m, "department.delete", key)


async def move(
    db: AsyncSession, m: ManagerIdentity, camera_id: UUID, area_id: UUID
) -> None:
    target = await area(db, m.org_id, area_id)
    camera = await get_camera(db, m.org_id, camera_id, True)
    if camera.last_status not in ("offline", "stopped"):
        raise HTTPException(409, "Stop the camera before moving it.")
    camera.area_id = target.id
    audit(db, m, "camera.move", camera.id)
