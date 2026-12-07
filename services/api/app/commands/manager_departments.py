"""Set one manager's department access from the local operator terminal."""

import argparse
import asyncio
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.database import create_database_engine, create_session_factory
from app.models import Department, DepartmentAccessChange, ManagerDepartment, User


async def assign(
    db: AsyncSession, org: UUID, manager: UUID, departments: set[UUID] | None
) -> None:
    user = await db.scalar(
        select(User)
        .where(User.org_id == org, User.id == manager, User.role == "manager")
        .with_for_update()
    )
    if user is None:
        raise ValueError("Manager not found in this organization.")
    if departments:
        valid = set(
            await db.scalars(
                select(Department.id).where(
                    Department.org_id == org, Department.id.in_(departments)
                )
            )
        )
        if departments != valid:
            raise ValueError("Department not found in this organization.")
    await db.execute(
        delete(ManagerDepartment).where(
            ManagerDepartment.org_id == org, ManagerDepartment.user_id == manager
        )
    )
    user.department_restricted = departments is not None
    for key in departments or ():
        db.add(ManagerDepartment(org_id=org, user_id=manager, department_id=key))
    db.add(
        DepartmentAccessChange(
            org_id=org,
            manager_id=manager,
            restricted=departments is not None,
            department_count=len(departments or ()),
        )
    )


async def run(org: UUID, manager: UUID, departments: set[UUID] | None) -> None:
    engine = create_database_engine(Settings())
    try:
        async with create_session_factory(engine).begin() as db:
            await assign(db, org, manager, departments)
    finally:
        await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--org-id", type=UUID, required=True)
    parser.add_argument("--manager-id", type=UUID, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--all", action="store_true")
    mode.add_argument(
        "--departments",
        type=UUID,
        nargs="*",
        help="List allowed IDs, or omit all IDs to revoke access to every department.",
    )
    args = parser.parse_args()
    try:
        asyncio.run(
            run(
                args.org_id,
                args.manager_id,
                None if args.all else set(args.departments),
            )
        )
    except ValueError as error:
        parser.exit(1, str(error) + "\n")


if __name__ == "__main__":
    main()
