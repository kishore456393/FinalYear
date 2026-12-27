import asyncio
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.workspace import manager_guard
from app.models import Camera, EventCameraView, RetentionRun
from app.services.auth import ManagerIdentity
from app.services.monitor import observe, retention


def test_coverage_gaps_and_access(
    workspace: tuple[TestClient, ManagerIdentity, ManagerIdentity],
) -> None:
    client, _, other = workspace
    key = UUID(
        client.post(
            "/cameras",
            json={"name": "Test camera", "source_type": "webcam", "source": "0"},
        ).json()["id"]
    )
    start = datetime.now(UTC) - timedelta(seconds=90)

    async def record() -> None:
        async with client.app.state.database_sessions.begin() as db:
            camera = await db.get(Camera, key)
            for seconds, live in (
                (0, True),
                (5, True),
                (10, False),
                (15, False),
                (20, True),
            ):
                await observe(db, camera, live, start + timedelta(seconds=seconds), 10)
                await db.flush()

    asyncio.run(record())
    row = client.get("/reports/coverage").json()[0]
    assert (
        row["live_seconds"] == 10
        and row["observed_seconds"] == 20
        and len(row["gaps"]) == 1
    )
    assert client.get("/reports/coverage?start=invalid").status_code == 422
    client.app.dependency_overrides[manager_guard] = lambda: other
    assert client.get("/reports/coverage").json() == []
    del client.app.dependency_overrides[manager_guard]
    assert client.get("/reports/coverage").status_code == 401


def test_retention_expires_only_supporting_evidence(
    workspace: tuple[TestClient, ManagerIdentity, ManagerIdentity],
) -> None:
    client, m, _ = workspace
    client.post("/settings/demo-data").raise_for_status()
    event = client.get("/events").json()[0]
    cam = UUID(
        client.post(
            "/cameras", json={"name": "Fixture", "source": "0", "source_type": "webcam"}
        ).json()["id"]
    )
    cfg = client.app.state.config
    now = datetime.now(UTC)
    path = cfg.evidence_dir / str(m.org_id) / "support.jpg"
    path.write_bytes(b"fixture")

    async def check() -> None:
        async with client.app.state.database_sessions.begin() as db:
            primary = await db.get(EventCameraView, (m.org_id, UUID(event["event_id"])))
            primary.captured_at = now - timedelta(days=35)
            view = EventCameraView(
                org_id=m.org_id,
                view_id=uuid4(),
                event_id=primary.event_id,
                camera_id=cam,
                area_id=m.org_id,
                snapshot_key=f"{m.org_id}/support.jpg",
                clarity_score=0,
                is_primary=False,
                captured_at=primary.captured_at,
            )
            db.add(view)
            await db.flush()
            await retention(db, m.org_id, cfg, now)
            await db.flush()
            await retention(db, m.org_id, cfg, now)
            runs = list(
                await db.scalars(
                    select(RetentionRun).where(RetentionRun.org_id == m.org_id)
                )
            )
            assert len(runs) == 1 and runs[0].removed == 1 and runs[0].failed == 0
            assert (
                not path.exists()
                and view.snapshot_key is None
                and (cfg.evidence_dir / primary.snapshot_key).is_file()
            )

    asyncio.run(check())
    assert (
        client.patch("/settings", json={"primary_retention_days": 30}).status_code
        == 200
    )

    async def expire_primary() -> None:
        async with client.app.state.database_sessions.begin() as db:
            primary = await db.get(EventCameraView, (m.org_id, UUID(event["event_id"])))
            file = cfg.evidence_dir / primary.snapshot_key
            await retention(db, m.org_id, cfg, now + timedelta(days=2))
            assert not file.exists() and primary.snapshot_key is None

    asyncio.run(expire_primary())
    saved = next(
        r for r in client.get("/events").json() if r["event_id"] == event["event_id"]
    )
    assert not saved["views"][0]["available"]
    assert (
        client.post("/events/" + saved["event_id"] + "/evidence-url").status_code == 404
    )
