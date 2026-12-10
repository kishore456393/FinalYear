from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Camera
from app.repositories.scope import visible_areas


async def get_camera(
    db: AsyncSession,
    org: UUID,
    key: UUID,
    lock: bool = False,
    *,
    include_inactive: bool = False,
) -> Camera:
    stmt = select(Camera).where(
        Camera.org_id == org,
        Camera.id == key,
        Camera.area_id.in_(visible_areas(db, org)),
    )
    if not include_inactive:
        stmt = stmt.where(Camera.is_active.is_(True))
    camera = await db.scalar(stmt.with_for_update() if lock else stmt)
    if camera is None:
        raise HTTPException(404, "Camera not found.")
    return camera


async def cameras(db: AsyncSession, org: UUID) -> list[Camera]:
    return list(
        await db.scalars(
            select(Camera)
            .where(
                Camera.org_id == org,
                Camera.is_active.is_(True),
                Camera.area_id.in_(visible_areas(db, org)),
            )
            .order_by(Camera.name, Camera.id)
        )
    )
