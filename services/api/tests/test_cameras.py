import asyncio
from unittest.mock import AsyncMock
from uuid import UUID, uuid4

import httpx
from fastapi.testclient import TestClient
from pytest import MonkeyPatch
from sqlalchemy import select
from starlette.responses import StreamingResponse

from app.core.workspace import manager_guard
from app.models import AuditLog
from app.services.auth import ManagerIdentity


def test_camera_inventory_returns_live_rule_timers(
    workspace: tuple[TestClient, ManagerIdentity, ManagerIdentity],
    monkeypatch: MonkeyPatch,
) -> None:
    client, _, _ = workspace
    camera = client.post(
        "/cameras", json={"name": "Fixture", "source_type": "webcam", "source": "0"}
    ).json()
    diagnostic = {
        "motion": 0.02,
        "motion_limit": 0.045,
        "phone_overlap": None,
        "distance": None,
        "resting_pose": True,
        "inactivity_elapsed": 6,
        "inactivity_target": 10,
        "inactivity_fired": False,
        "resting_elapsed": 4,
        "resting_target": 8,
        "resting_fired": False,
    }
    response = httpx.Response(
        200,
        json={
            "cameras": {
                camera["id"]: {
                    "rules_ready": True,
                    "rules": {"1": diagnostic},
                    "status": "online",
                    "frame_age_seconds": 80,
                    "cpu_percent": 17,
                    "ram_percent": 51,
                    "reconnects": 2,
                    "face_quality": {"small": 5, "usable": 3},
                }
            }
        },
    )
    monkeypatch.setattr(
        "app.services.cameras.call_worker", AsyncMock(return_value=response)
    )
    row = client.get("/cameras").json()[0]
    assert row["stale"] and row["reconnects"] == 2
    assert row["cpu_percent"] == 17 and row["ram_percent"] == 51
    assert row["face_quality"]["small"] == 5 and row["face_quality"]["usable"] == 3
    assert row["rules_ready"] is True
    assert row["rules"]["1"] == diagnostic


def test_camera_validation_masking_and_media_scope(
    workspace: tuple[TestClient, ManagerIdentity, ManagerIdentity],
) -> None:
    client, manager, other = workspace
    secret = "sample-private-segment"
    data = {
        "name": "Door",
        "source_type": "rtsp",
        "source": f"rtsp://demo:{secret}@camera.example/video",
    }
    response = client.post("/cameras", json=data)
    assert response.status_code == 201 and secret not in response.text
    assert response.json()["source_label"] == "rtsp://camera.example"
    key = response.json()["id"]
    assert (
        client.post("/cameras", json={**data, "source": "file:///test"}).status_code
        == 422
    )
    grant = client.post(f"/cameras/{key}/live-url").json()["url"].removeprefix("/api")
    assert client.get(grant + "invalid").status_code == 403
    client.app.dependency_overrides[manager_guard] = lambda: ManagerIdentity(
        id=manager.id, org_id=manager.org_id, session_id=uuid4()
    )
    assert client.get(grant).status_code == 403
    client.app.dependency_overrides[manager_guard] = lambda: other
    assert client.get("/cameras").json() == []
    assert client.post(f"/cameras/{key}/start").status_code == 404
    assert client.patch(f"/cameras/{key}", json=data).status_code == 404
    assert client.post(f"/cameras/{key}/live-url").status_code == 404
    assert client.get(grant).status_code == 404
    del client.app.dependency_overrides[manager_guard]
    assert client.get(grant).status_code == 401
    assert client.get("/cameras").status_code == 401


def test_media_views_are_audited_per_request(
    workspace: tuple[TestClient, ManagerIdentity, ManagerIdentity],
    monkeypatch: MonkeyPatch,
) -> None:
    client, manager, other = workspace
    monkeypatch.setattr(
        "app.routers.cameras.live",
        AsyncMock(
            side_effect=lambda *_: StreamingResponse(iter([b"synthetic stream"]))
        ),
    )
    assert client.post("/settings/demo-data").status_code == 200
    event_id = client.get("/events").json()[0]["event_id"]
    camera = client.post(
        "/cameras", json={"name": "Fixture", "source_type": "webcam", "source": "0"}
    )
    assert camera.status_code == 201
    camera_id = camera.json()["id"]
    paths = [
        (f"/cameras/{camera_id}/live-url", "media.view.live", camera_id),
        (f"/events/{event_id}/evidence-url", "media.view.snapshot", event_id),
    ]
    for path, _, _ in paths:
        grant = client.post(path).json()["url"].removeprefix("/api")
        assert client.get(grant).status_code == 200
        assert client.get(grant).status_code == 200
        client.app.dependency_overrides[manager_guard] = lambda: other
        assert client.get(grant).status_code == 404
        del client.app.dependency_overrides[manager_guard]
        assert client.get(grant).status_code == 401
        client.app.dependency_overrides[manager_guard] = lambda: manager

    live_grant = client.post(f"/cameras/{camera_id}/live-url").json()["url"]
    assert client.delete(f"/cameras/{camera_id}").status_code == 204
    assert client.get(live_grant.removeprefix("/api")).status_code == 404

    async def read_audit() -> list[AuditLog]:
        async with client.app.state.database_sessions() as db:
            query = select(AuditLog).where(
                AuditLog.org_id.in_([manager.org_id, other.org_id]),
                AuditLog.action.in_([item[1] for item in paths]),
            )
            return list(await db.scalars(query))

    records = asyncio.run(read_audit())
    assert len(records) == 4
    for _, action, key in paths:
        entries = [record for record in records if record.action == action]
        assert len(entries) == 2
        for record in entries:
            assert record.org_id == manager.org_id
            assert record.user_id == manager.id
            assert record.target_id == UUID(key)
            assert record.at is not None
