from datetime import datetime
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import ColumnElement, and_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ActivityEvent as Event
from app.models import Area, Camera, Department, Employee, EventCameraView, RuleSettings
from app.repositories.scope import scope, visible_areas
from app.schemas.events import EventView, EvidenceView, Thresholds


async def thresholds(db: AsyncSession, org: UUID) -> Thresholds:
    row = await db.get(RuleSettings, org)
    values = dict(row.thresholds) if row else {}
    if "phone_seconds" in values:
        values["phone_seconds"] = max(3, values["phone_seconds"])
    return Thresholds.model_validate(values)


def visible_events(db: AsyncSession, org: UUID) -> tuple[ColumnElement[bool], ...]:
    return (
        Event.org_id == org,
        Event.deleted_at.is_(None),
        Event.recorded_area_id.in_(visible_areas(db, org)),
    )


async def event(db: AsyncSession, org: UUID, key: UUID, lock: bool = False) -> Event:
    q = select(Event).where(*visible_events(db, org), Event.event_id == key)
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
        .where(*visible_events(db, org))
    )
    if key:
        q = q.where(Event.event_id == key)
    rows = await db.execute(
        q.order_by(Event.rule_fired_at.desc(), Event.event_id.desc())
    )
    records = rows.all()
    partner_ids = {row.partner_id for row, _, _ in records if row.partner_id}
    partners: dict[UUID, str] = {}
    if partner_ids:
        query = select(Employee.id, Employee.name).where(
            Employee.org_id == org, Employee.id.in_(partner_ids)
        )
        allowed = scope(db)
        if allowed is not None:
            query = query.where(Employee.department_id.in_(allowed))
        partners = {k: v for k, v in await db.execute(query)}
    views: dict[UUID, list[EvidenceView]] = {}
    view_query = (
        select(EventCameraView, Camera.name, Area, Department)
        .join(Area, (Area.org_id == org) & (Area.id == EventCameraView.area_id))
        .join(
            Department,
            (Department.org_id == org) & (Department.id == Area.department_id),
        )
        .join(
            Camera,
            (Camera.org_id == EventCameraView.org_id)
            & (Camera.id == EventCameraView.camera_id),
        )
        .where(
            EventCameraView.org_id == org,
            EventCameraView.event_id.in_([row.event_id for row, _, _ in records]),
            EventCameraView.area_id.in_(visible_areas(db, org)),
        )
        .order_by(EventCameraView.is_primary.desc(), EventCameraView.view_id)
    )
    for item, name, room, dept in await db.execute(view_query):
        views.setdefault(item.event_id, []).append(
            EvidenceView(
                view_id=item.view_id,
                area_id=room.id,
                area=room.name,
                department_id=dept.id,
                department=dept.name,
                camera_id=item.camera_id,
                camera=name,
                clarity_score=item.clarity_score,
                is_primary=item.is_primary,
                available=item.snapshot_key is not None,
            )
        )
    return [
        EventView(
            partner_identity=partners.get(row.partner_id),
            views=views.get(row.event_id, []),
            **{
                k: getattr(row, k)
                for k in EventView.model_fields
                if k not in {"identity", "camera", "views", "partner_identity"}
            },
            camera=camera,
            identity=name or "Unidentified",
        )
        for row, camera, name in records
    ]


async def soft_delete_visible_events(
    db: AsyncSession, org: UUID, deleted_at: datetime
) -> int:
    result = await db.execute(
        update(Event)
        .where(*visible_events(db, org))
        .values(deleted_at=deleted_at)
        .execution_options(synchronize_session=False)
    )
    return result.rowcount


async def primary_snapshot(db: AsyncSession, org: UUID, key: UUID) -> Event:
    row = await event(db, org, key)
    available = await db.scalar(
        select(EventCameraView.snapshot_key).where(
            EventCameraView.org_id == org,
            EventCameraView.event_id == key,
            EventCameraView.is_primary,
            EventCameraView.area_id.in_(visible_areas(db, org)),
        )
    )
    if not available or available != row.snapshot_key:
        raise HTTPException(404, "Snapshot unavailable.")
    return row


async def supporting_view(db: AsyncSession, org: UUID, key: UUID) -> EventCameraView:
    view = await db.scalar(
        select(EventCameraView).where(
            EventCameraView.org_id == org,
            EventCameraView.view_id == key,
            EventCameraView.snapshot_key.is_not(None),
            EventCameraView.area_id.in_(visible_areas(db, org)),
        )
    )
    if view is None:
        raise HTTPException(404, "View unavailable.")
    await event(db, org, view.event_id)
    return view
