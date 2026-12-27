import os
import struct
import zlib
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import UUID, uuid5

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.workspace import audit
from app.models import (
    ActivityEvent,
    Area,
    Camera,
    Consent,
    Employee,
    EventCameraView,
    FaceEmbedding,
    Organization,
)
from app.repositories.cameras import get_camera
from app.repositories.departments import employee_department
from app.repositories.events import (
    event,
    listing,
    soft_delete_visible_events,
    thresholds,
)
from app.schemas.events import (
    EncryptedTemplate,
    EventInput,
    EventView,
    Review,
    TemplateFeed,
)
from app.services.auth import ManagerIdentity
from app.services.employees import eligible


async def template_feed(db: AsyncSession, org: UUID) -> TemplateFeed:
    stmt = (
        select(FaceEmbedding, Employee.name, Employee.code, Employee.department_id)
        .join(
            Employee,
            (Employee.org_id == FaceEmbedding.org_id)
            & (Employee.id == FaceEmbedding.employee_id),
        )
        .where(
            FaceEmbedding.org_id == org,
            Employee.is_active,
            select(Consent.employee_id)
            .where(
                Consent.org_id == org,
                Consent.employee_id == Employee.id,
                Consent.withdrawn_at.is_(None),
            )
            .exists(),
        )
        .order_by(FaceEmbedding.employee_id, FaceEmbedding.pose)
    )
    records = (await db.execute(stmt)).all()
    templates = [
        EncryptedTemplate(
            employee_id=face.employee_id,
            code=code,
            name=name,
            ciphertext=face.ciphertext.decode("ascii"),
        )
        for face, name, code, _ in records
    ]
    return TemplateFeed(
        org_id=org,
        departments={face.employee_id: dep for face, _, _, dep in records},
        templates=templates,
        thresholds=await thresholds(db, org),
    )


def write_snapshot(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(data)
        except OSError:
            f.close()
            tmp.unlink(missing_ok=True)
            raise
    try:
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


async def ingest(
    db: AsyncSession,
    org: UUID,
    c: Settings,
    data: EventInput,
    image: bytes,
    synthetic: bool = False,
) -> UUID:
    # Serialize candidate selection and replay checks across this site's cameras.
    await db.scalar(
        select(Organization.id).where(Organization.id == org).with_for_update()
    )
    camera = await get_camera(db, org, data.camera_id, True, include_inactive=synthetic)
    existing = await db.get(EventCameraView, (org, data.event_id))
    if existing:
        if existing.camera_id != camera.id:
            raise HTTPException(409, "Event identifier conflict.")
        return existing.event_id
    room = await db.get(Area, (org, camera.area_id))
    review_needed = data.needs_review
    employee_id = data.employee_id
    if employee_id:
        try:
            employee = await eligible(db, org, employee_id, lock=True)
            if room.department_id != org and employee.department_id not in (
                org,
                room.department_id,
            ):
                employee_id = None
                review_needed = True
        except HTTPException as error:
            if error.status_code == 404:
                raise
            if error.status_code != 409:
                raise
            employee_id = None
    partner_id = data.partner_id
    if partner_id:
        try:
            partner = await eligible(db, org, partner_id, lock=True)
            if partner_id == employee_id or (
                room.department_id != org
                and partner.department_id not in (org, room.department_id)
            ):
                partner_id = None
        except HTTPException as exc:
            if exc.status_code not in (404, 409):
                raise
            partner_id = None
    key = f"{org}/{data.event_id}." + ("png" if synthetic else "jpg")
    window = (await thresholds(db, org)).fusion_window_seconds
    station = (
        camera.station_id
        if camera.mode == "single"
        else (
            data.station_id
            if any(r["station_id"] == str(data.station_id) for r in camera.regions)
            else None
        )
    )
    row = None
    if window and not review_needed and (employee_id or station):
        delta = timedelta(seconds=window)
        other_view = (
            select(EventCameraView.view_id)
            .where(
                EventCameraView.org_id == org,
                EventCameraView.event_id == ActivityEvent.event_id,
                EventCameraView.camera_id == camera.id,
            )
            .exists()
        )
        same_station = (
            select(EventCameraView.view_id)
            .where(
                EventCameraView.org_id == org,
                EventCameraView.event_id == ActivityEvent.event_id,
                EventCameraView.station_id == station,
            )
            .exists()
        )
        subject = (
            ActivityEvent.employee_id == employee_id if employee_id else same_station
        )
        if station and employee_id:
            subject = subject | (ActivityEvent.employee_id.is_(None) & same_station)
        if data.activity == "extended_interaction":
            subject = subject & (ActivityEvent.partner_id == partner_id)
        candidates = (
            select(ActivityEvent)
            .join(
                Area,
                (Area.org_id == ActivityEvent.org_id)
                & (Area.id == ActivityEvent.recorded_area_id),
            )
            .where(
                ActivityEvent.org_id == org,
                Area.department_id == room.department_id,
                ActivityEvent.activity == data.activity,
                ActivityEvent.deleted_at.is_(None),
                ActivityEvent.synthetic == synthetic,
                ActivityEvent.started_at.between(
                    data.started_at - delta, data.started_at + delta
                ),
                subject,
                ~other_view,
            )
            .with_for_update()
        )
        matches = list(await db.scalars(candidates.limit(2)))
        if len(matches) == 1:
            row = matches[0]
    primary = row is None
    if row is None:
        row = ActivityEvent(
            **data.model_dump(
                exclude={
                    "employee_id",
                    "partner_id",
                    "identity_confidence",
                    "station_id",
                    "clarity_score",
                    "needs_review",
                }
            ),
            partner_id=partner_id,
            employee_id=employee_id,
            identity_confidence=data.identity_confidence if employee_id else None,
            org_id=org,
            recorded_area_id=camera.area_id,
            snapshot_key=key,
            synthetic=synthetic,
            severity="needs_review"
            if review_needed
            or data.activity == "extended_interaction"
            or (camera.mode == "several" and not employee_id and not station)
            else "alert",
        )
        db.add(row)
        await db.flush()
    else:
        previous = (
            await db.scalars(
                select(EventCameraView).where(
                    EventCameraView.org_id == org,
                    EventCameraView.event_id == row.event_id,
                    EventCameraView.is_primary,
                )
            )
        ).one()
        if data.clarity_score > previous.clarity_score:
            previous.is_primary = False
            await db.flush()
            row.snapshot_key = key
            row.camera_id = camera.id
            primary = True
        if employee_id and row.employee_id is None:
            row.employee_id = employee_id
            row.identity_confidence = data.identity_confidence
    db.add(
        EventCameraView(
            org_id=org,
            view_id=data.event_id,
            event_id=row.event_id,
            camera_id=camera.id,
            area_id=camera.area_id,
            station_id=station,
            snapshot_key=key,
            clarity_score=data.clarity_score,
            is_primary=primary,
            captured_at=data.rule_fired_at,
        )
    )
    await db.flush()
    write_snapshot(c.evidence_dir / key, image)
    return row.event_id


async def review(
    db: AsyncSession, m: ManagerIdentity, key: UUID, data: Review
) -> EventView:
    if data.employee_id:
        await eligible(db, m.org_id, data.employee_id, lock=True)
    row = await event(db, m.org_id, key, True)
    if data.status:
        row.status = data.status
        row.rejection_reason = data.rejection_reason
    if "employee_id" in data.model_fields_set:
        if data.employee_id and row.partner_id == data.employee_id:
            raise HTTPException(422, "The two participants must differ.")
        row.employee_id = data.employee_id
        row.identity_confidence = None
    audit(db, m, "event.review." + row.status, key)
    await db.flush()
    return (await listing(db, m.org_id, key))[0]


async def remove_event(db: AsyncSession, manager: ManagerIdentity, key: UUID) -> None:
    row = await event(db, manager.org_id, key, True)
    row.deleted_at = datetime.now(UTC)
    audit(db, manager, "event.delete", key)


async def remove_all_events(db: AsyncSession, manager: ManagerIdentity) -> int:
    deleted = await soft_delete_visible_events(db, manager.org_id, datetime.now(UTC))
    audit(db, manager, "event.delete_all")
    return deleted


def synthetic_snapshot(index: int) -> bytes:
    width, height = 320, 180

    def chunk(kind: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + kind
            + data
            + struct.pack(">I", zlib.crc32(kind + data))
        )

    rows = bytearray()
    for y in range(height):
        rows.append(0)
        for x in range(width):
            left = 60 + index * 3 % 110
            outline = (left <= x <= left + 44 and y in (43, 44, 141, 142)) or (
                43 <= y <= 142 and x in (left, left + 1, left + 43, left + 44)
            )
            rows.extend(
                (125, 228, 169)
                if outline
                else ((36, 64, 61) if y % 24 == 0 or x % 32 == 0 else (18, 40, 38))
            )
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(rows))
        + chunk(b"IEND", b"")
    )


async def seed(db: AsyncSession, m: ManagerIdentity, c: Settings) -> int:
    await db.scalar(
        select(Organization).where(Organization.id == m.org_id).with_for_update()
    )
    camera_id = uuid5(m.org_id, "demo.camera")
    if not await db.get(Camera, camera_id):
        db.add(
            Camera(
                id=camera_id,
                area_id=m.org_id,
                org_id=m.org_id,
                name="Demo · Studio",
                source_type="file",
                source_label="Synthetic events",
                rtsp_url_encrypted="",
                is_active=False,
            )
        )
        await db.flush()
    added = 0
    now = datetime.now(UTC).replace(second=0, microsecond=0)
    demo_ids = []
    department = await employee_department(db, m.org_id, "Synthetic fixtures")
    for alias in ("Aster", "Birch", "Cedar"):
        key = uuid5(m.org_id, "demo.employee." + alias)
        if not await db.get(Employee, (m.org_id, key)):
            db.add(
                Employee(
                    org_id=m.org_id,
                    id=key,
                    code="DEMO-" + key.hex[:10],
                    name="Demo · " + alias,
                    department="Synthetic fixtures",
                    department_id=department.id,
                    is_active=False,
                )
            )
        demo_ids.append(key)
    await db.flush()
    for i in range(24):
        key = uuid5(m.org_id, f"demo.event.{i}")
        if await db.get(ActivityEvent, (m.org_id, key)):
            continue
        fired = now - timedelta(hours=i * 3)
        data = EventInput(
            event_id=key,
            camera_id=camera_id,
            activity=("phone_use", "inactivity", "resting", "extended_interaction")[
                i % 4
            ],
            started_at=fired - timedelta(seconds=15 + i),
            ended_at=fired,
            rule_fired_at=fired,
            confidence=0.80 + (i % 10) / 100,
        )
        await ingest(db, m.org_id, c, data, synthetic_snapshot(i), True)
        if i % 4:
            row = await event(db, m.org_id, key)
            row.employee_id = demo_ids[i % 3]
        added += 1
    audit(db, m, "demo.seed")
    return added
