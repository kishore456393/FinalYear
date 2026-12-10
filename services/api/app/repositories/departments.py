from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Department, Organization
from app.repositories.scope import require_department, require_site


async def employee_department(db: AsyncSession, org: UUID, name: str) -> Department:
    """Resolve legacy free-text assignments and serialize first-time creation."""
    await db.scalar(
        select(Organization.id).where(Organization.id == org).with_for_update()
    )
    query = select(Department).where(
        Department.org_id == org, Department.name == (name or "Unassigned")
    )
    department = await db.scalar(query.with_for_update())
    if department is None:
        require_site(db)
        department = Department(org_id=org, name=name)
        db.add(department)
        await db.flush()
    require_department(db, department.id)
    if department.archived:
        raise HTTPException(409, "Choose a current department for this employee.")
    return department
