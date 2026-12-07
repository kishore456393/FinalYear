from datetime import datetime
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Area, Camera, CoveragePeriod, Department
from app.repositories.scope import visible_areas
from app.services.monitor import utc


class Gap(BaseModel):
    start: datetime
    end: datetime


class Coverage(BaseModel):
    camera_id: UUID
    camera: str
    area_id: UUID
    department_id: UUID
    department: str
    live_seconds: float = 0
    observed_seconds: float = 0
    gaps: list[Gap] = []


async def coverage(
    db: AsyncSession, org: UUID, start: datetime, end: datetime
) -> list[Coverage]:
    q = (
        select(CoveragePeriod, Camera.name, Area.department_id, Department.name)
        .join(Camera, (Camera.org_id == org) & (Camera.id == CoveragePeriod.camera_id))
        .join(Area, (Area.org_id == org) & (Area.id == CoveragePeriod.area_id))
        .join(
            Department,
            (Department.org_id == org) & (Department.id == Area.department_id),
        )
        .where(
            CoveragePeriod.org_id == org,
            CoveragePeriod.area_id.in_(visible_areas(db, org)),
            CoveragePeriod.ends_at >= start,
            CoveragePeriod.starts_at <= end,
        )
        .order_by(CoveragePeriod.starts_at)
    )
    result = {}
    for row, name, dept, label in await db.execute(q):
        key = (row.camera_id, row.area_id)
        if key not in result:
            result[key] = Coverage(
                camera_id=row.camera_id,
                camera=name,
                area_id=row.area_id,
                department_id=dept,
                department=label,
            )
        item = result[key]
        a = max(start, utc(row.starts_at))
        b = min(end, utc(row.ends_at))
        duration = max(0, (b - a).total_seconds())
        item.observed_seconds += duration
        if row.live:
            item.live_seconds += duration
        else:
            item.gaps.append(Gap(start=a, end=b))
    return list(result.values())
