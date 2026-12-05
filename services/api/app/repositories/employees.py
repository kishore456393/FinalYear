from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Consent, Employee, FaceEmbedding
from app.repositories.scope import scope
from app.schemas.employees import CaptureResult, EmployeeView


async def employee(
    db: AsyncSession, org: UUID, key: UUID, *, lock: bool = False
) -> Employee:
    query = select(Employee).where(
        Employee.org_id == org, Employee.id == key, Employee.deleted_at.is_(None)
    )
    allowed = scope(db)
    if allowed is not None:
        query = query.where(Employee.department_id.in_(allowed))
    row = await db.scalar(query.with_for_update() if lock else query)
    if row is None:
        raise HTTPException(404, "Employee not found.")
    return row


async def active_consent(db: AsyncSession, org: UUID, key: UUID) -> Consent | None:
    return await db.scalar(
        select(Consent).where(
            Consent.org_id == org,
            Consent.employee_id == key,
            Consent.withdrawn_at.is_(None),
        )
    )


async def directory(
    db: AsyncSession, org: UUID, key: UUID | None = None
) -> list[EmployeeView]:
    query = (
        select(Employee)
        .where(Employee.org_id == org, Employee.deleted_at.is_(None))
        .order_by(Employee.name, Employee.id)
    )
    consents = select(Consent.employee_id).where(
        Consent.org_id == org, Consent.withdrawn_at.is_(None)
    )
    poses = select(
        FaceEmbedding.employee_id, FaceEmbedding.pose, FaceEmbedding.quality
    ).where(FaceEmbedding.org_id == org)
    allowed = scope(db)
    if allowed is not None:
        query = query.where(Employee.department_id.in_(allowed))
        visible = select(Employee.id).where(
            Employee.org_id == org, Employee.department_id.in_(allowed)
        )
        poses = poses.where(FaceEmbedding.employee_id.in_(visible))
        consents = consents.where(Consent.employee_id.in_(visible))
    if key:
        query = query.where(Employee.id == key)
        consents = consents.where(Consent.employee_id == key)
        poses = poses.where(FaceEmbedding.employee_id == key)
    consented = set(await db.scalars(consents))
    by_employee: dict[UUID, list[CaptureResult]] = {}
    for employee_id, pose, quality in await db.execute(
        poses.order_by(FaceEmbedding.pose)
    ):
        by_employee.setdefault(employee_id, []).append(
            CaptureResult(pose=pose, quality=quality)
        )
    return [
        EmployeeView(
            id=row.id,
            code=row.code,
            name=row.name,
            department=row.department,
            is_active=row.is_active,
            consent=row.id in consented,
            poses=[capture.pose for capture in by_employee.get(row.id, [])],
            captures=by_employee.get(row.id, []),
        )
        for row in await db.scalars(query)
    ]
