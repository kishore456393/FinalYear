from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ActivityEvent as Event
from app.models import Camera, Employee, RuleSettings
from app.repositories.scope import visible_areas
from app.schemas.events import EventView, Thresholds


async def thresholds(db: AsyncSession, org: UUID) -> Thresholds:
    row = await db.get(RuleSettings, org)
    values = dict(row.thresholds) if row else {}
    if "phone_seconds" in values:
        values["phone_seconds"] = max(3, values["phone_seconds"])
    return Thresholds.model_validate(values)


async def event(db: AsyncSession, org: UUID, key: UUID, lock: bool = False) -> Event:
    q = select(Event).where(
        Event.org_id == org,
        Event.event_id == key,
        Event.deleted_at.is_(None),
        Event.recorded_area_id.in_(visible_areas(db, org)),
    )
    row = await db.scalar(q.with_for_update() if lock else q)
    if not row:
        raise HTTPException(404, "Event not found.")
    return row


async def listing(
    db: AsyncSession, org: UUID, key: UUID | None = None
) -> list[EventView]:
    q = (
        select(Event, Camera.name, Employee.name)
        .join(Camera, and_(Camera.org_id == Event.org_id, Camera.id == Event.camera_id))
        .outerjoin(
            Employee,
            and_(Employee.org_id == Event.org_id, Employee.id == Event.employee_id),
        )
        .where(
            Event.org_id == org,
            Event.deleted_at.is_(None),
            Event.recorded_area_id.in_(visible_areas(db, org)),
        )
    )
    if key:
        q = q.where(Event.event_id == key)
    rows = await db.execute(
        q.order_by(Event.rule_fired_at.desc(), Event.event_id.desc())
    )
    return [
        EventView(
            **{
                k: getattr(row, k)
                for k in EventView.model_fields
                if k not in {"identity", "camera"}
            },
            camera=camera,
            identity=name or "Unidentified",
        )
        for row, camera, name in rows
    ]
