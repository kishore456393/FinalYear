from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Area, ManagerDepartment, User


async def load_scope(db: AsyncSession, org: UUID, manager: UUID) -> None:
    restricted = await db.scalar(
        select(User.department_restricted).where(
            User.org_id == org, User.id == manager, User.is_active
        )
    )
    if restricted is None:
        raise HTTPException(404, "Manager not found.")
    if restricted:
        db.info["departments"] = frozenset(
            await db.scalars(
                select(ManagerDepartment.department_id).where(
                    ManagerDepartment.org_id == org,
                    ManagerDepartment.user_id == manager,
                )
            )
        )


def scope(db: AsyncSession) -> frozenset[UUID] | None:
    return db.info.get("departments")


def require_department(db: AsyncSession, key: UUID) -> None:
    allowed = scope(db)
    if allowed is not None and key not in allowed:
        raise HTTPException(404, "Department not found.")


def require_site(db: AsyncSession) -> None:
    if scope(db) is not None:
        raise HTTPException(404, "Resource not found.")


def visible_areas(db: AsyncSession, org: UUID) -> Select[tuple[UUID]]:
    query = select(Area.id).where(Area.org_id == org)
    allowed = scope(db)
    return (
        query.where(Area.department_id.in_(allowed)) if allowed is not None else query
    )
