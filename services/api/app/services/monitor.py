import asyncio
import logging
from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.models import (
    Camera,
    CoveragePeriod,
    EventCameraView,
    Organization,
    RetentionRun,
)
from app.repositories.events import thresholds
from app.repositories.setup import saved_org_id
from app.services.inference_client import call_worker


def utc(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=UTC)


async def observe(
    db: AsyncSession, camera: Camera, live: bool, now: datetime, grace: float
) -> None:
    last = await db.scalar(
        select(CoveragePeriod)
        .where(
            CoveragePeriod.org_id == camera.org_id,
            CoveragePeriod.camera_id == camera.id,
        )
        .order_by(CoveragePeriod.starts_at.desc())
        .limit(1)
    )
    if last and now <= utc(last.ends_at):
        return

    def add(start: datetime, end: datetime, covered: bool, area: UUID) -> None:
        db.add(
            CoveragePeriod(
                org_id=camera.org_id,
                camera_id=camera.id,
                area_id=area,
                starts_at=start,
                ends_at=end,
                live=covered,
            )
        )

    if last:
        end = utc(last.ends_at)
        expired = (now - end).total_seconds() > grace
        if expired and last.live:
            boundary = end + timedelta(microseconds=1)
            add(boundary, now - timedelta(microseconds=1), False, last.area_id)
        elif last.area_id == camera.area_id and last.live == live:
            last.ends_at = now
            return
        else:
            last.ends_at = now
    add(now, now, live, camera.area_id)


async def retention(db: AsyncSession, org: UUID, c: Settings, now: datetime) -> None:
    previous = await db.scalar(
        select(RetentionRun.at)
        .where(RetentionRun.org_id == org)
        .order_by(RetentionRun.at.desc())
        .limit(1)
    )
    if previous and (now - utc(previous)).total_seconds() < c.retention_job_seconds:
        return
    policy = await thresholds(db, org)
    expired = (~EventCameraView.is_primary) & (
        EventCameraView.captured_at < now - timedelta(days=policy.retention_days)
    )
    if policy.primary_retention_days:
        expired |= EventCameraView.is_primary & (
            EventCameraView.captured_at
            < now - timedelta(days=policy.primary_retention_days)
        )
    old = (
        select(EventCameraView)
        .where(
            EventCameraView.org_id == org,
            expired,
            EventCameraView.snapshot_key.is_not(None),
        )
        .with_for_update()
    )
    removed = failed = 0
    for view in await db.scalars(old):
        path = (c.evidence_dir / view.snapshot_key).resolve()
        if path.parent != (c.evidence_dir / str(org)).resolve():
            failed += 1
            continue
        try:
            path.unlink(missing_ok=True)
        except OSError:
            failed += 1
            continue
        view.snapshot_key = None
        removed += 1
    db.add(RetentionRun(org_id=org, at=now, removed=removed, failed=failed))


async def monitor(factory: async_sessionmaker[AsyncSession], c: Settings) -> None:
    while True:
        await asyncio.sleep(c.coverage_poll_seconds)
        try:
            try:
                stats = (await call_worker(c, "/metrics", method="GET")).json()[
                    "cameras"
                ]
            except HTTPException:
                stats = {}
            async with factory() as db:
                orgs = list(await db.scalars(select(Organization.id)))
            for org in orgs:
                async with factory.begin() as db:
                    await db.scalar(
                        select(Organization.id)
                        .where(Organization.id == org)
                        .with_for_update()
                    )
                    if org == (c.auth_org_id or await saved_org_id(db)):
                        settings = await thresholds(db, org)
                        try:
                            await call_worker(
                                c,
                                "/budget",
                                payload=settings.model_dump(
                                    include={
                                        "shared_fps",
                                        "minimum_camera_fps",
                                        "active_camera_cap",
                                    }
                                ),
                            )
                        except HTTPException:
                            pass
                    now = datetime.now(UTC)
                    for camera in await db.scalars(
                        select(Camera).where(Camera.org_id == org, Camera.is_active)
                    ):
                        item = stats.get(str(camera.id), {})
                        live = (
                            item.get("status") == "online"
                            and item.get("frame_age_seconds") is not None
                            and item["frame_age_seconds"] <= c.coverage_poll_seconds * 2
                        )
                        await observe(
                            db, camera, live, now, c.coverage_poll_seconds * 2
                        )
                    await retention(db, org, c, now)
        except (SQLAlchemyError, OSError, ValueError, KeyError):
            logging.getLogger(__name__).warning("monitor_cycle_failed")
