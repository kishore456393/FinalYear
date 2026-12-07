from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.workspace import audit
from app.models import ShiftAssignment
from app.schemas.shifts import ShiftInput, ShiftView
from app.services.auth import ManagerIdentity
from app.services.departments import department
from app.services.employees import eligible


async def listing(db: AsyncSession, m: ManagerIdentity, key: UUID) -> list[ShiftView]:
    await department(db, m.org_id, key)
    query = (
        select(ShiftAssignment)
        .where(ShiftAssignment.org_id == m.org_id, ShiftAssignment.department_id == key)
        .order_by(ShiftAssignment.starts_at)
    )
    audit(db, m, "roster.read", key)
    return [ShiftView.model_validate(r) for r in await db.scalars(query)]


async def save(
    db: AsyncSession, m: ManagerIdentity, key: UUID, data: ShiftInput
) -> ShiftView:
    await department(db, m.org_id, key)
    employee = await eligible(db, m.org_id, data.employee_id, lock=True)
    if employee.department_id != key:
        raise HTTPException(404, "Employee unavailable.")
    overlap = select(ShiftAssignment.id).where(
        ShiftAssignment.org_id == m.org_id,
        ShiftAssignment.department_id == key,
        ShiftAssignment.station_id == data.station_id,
        ShiftAssignment.starts_at < data.ends_at,
        ShiftAssignment.ends_at > data.starts_at,
    )
    if await db.scalar(overlap):
        raise HTTPException(409, "Station already assigned for this shift.")
    row = ShiftAssignment(org_id=m.org_id, department_id=key, **data.model_dump())
    db.add(row)
    await db.flush()
    audit(db, m, "roster.assign", row.id)
    return ShiftView.model_validate(row)


async def remove(db: AsyncSession, m: ManagerIdentity, key: UUID, shift: UUID) -> None:
    await department(db, m.org_id, key)
    row = await db.scalar(
        select(ShiftAssignment).where(
            ShiftAssignment.org_id == m.org_id,
            ShiftAssignment.department_id == key,
            ShiftAssignment.id == shift,
        )
    )
    if not row:
        raise HTTPException(404, "Assignment unavailable.")
    await db.delete(row)
    audit(db, m, "roster.remove", shift)
