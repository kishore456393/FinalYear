import asyncio
import json
from datetime import UTC, datetime
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.commands.manager_departments import assign
from app.core.workspace import manager_guard
from app.models import AuditLog
from app.services.auth import ManagerIdentity


def record_event(client: TestClient, camera: str) -> str:
    now = datetime.now(UTC).isoformat()
    event_id = str(uuid4())
    event = {
        "event_id": event_id,
        "camera_id": camera,
        "started_at": now,
        "ended_at": now,
        "rule_fired_at": now,
        "activity": "extended_interaction",
        "confidence": 0.9,
    }
    token = client.app.state.config.api_service_token.get_secret_value()
    response = client.post(
        "/internal/events",
        data={"event": json.dumps(event)},
        files={
            "snapshot": (
                "test.jpg",
                b"\xff\xd8\xff\xe0fixture\xff\xd9",
                "image/jpeg",
            )
        },
        headers={"X-Service-Token": token},
    )
    assert response.status_code == 200
    return event_id


def test_bulk_delete_uses_the_recorded_department(
    workspace: tuple[TestClient, ManagerIdentity, ManagerIdentity],
) -> None:
    client, manager, _ = workspace
    department_id = client.post("/departments", json={"name": "Studio"}).json()["id"]
    area_id = client.post(
        f"/departments/{department_id}/areas", json={"name": "West"}
    ).json()["id"]
    camera_id = client.post(
        "/cameras", json={"name": "Fixture", "source_type": "webcam", "source": "0"}
    ).json()["id"]
    original = record_event(client, camera_id)
    assert (
        client.patch(
            f"/cameras/{camera_id}/area", json={"area_id": area_id}
        ).status_code
        == 204
    )
    moved = record_event(client, camera_id)

    async def set_departments(departments: set[UUID]) -> None:
        async with client.app.state.database_sessions.begin() as db:
            await assign(db, manager.org_id, manager.id, departments)

    asyncio.run(set_departments({UUID(department_id)}))
    assert client.get("/events").json()[0]["event_id"] == moved
    assert client.delete("/events").json() == {"deleted": 1}
    assert client.get("/events").json() == []

    asyncio.run(set_departments({manager.org_id}))
    assert [row["event_id"] for row in client.get("/events").json()] == [original]

    async def check_audit() -> None:
        async with client.app.state.database_sessions() as db:
            entry = await db.scalar(
                select(AuditLog).where(
                    AuditLog.org_id == manager.org_id,
                    AuditLog.action == "event.delete_all",
                )
            )
            assert entry is not None and entry.user_id == manager.id

    asyncio.run(check_audit())


def test_hierarchy_scope_and_history(
    workspace: tuple[TestClient, ManagerIdentity, ManagerIdentity],
) -> None:
    client, manager, other = workspace
    group = client.post("/departments", json={"name": "Studio"}).json()
    dept = group["id"]
    room = client.post(f"/departments/{dept}/areas", json={"name": "West"}).json()["id"]
    key = client.post(
        "/cameras",
        json={"name": "A", "source_type": "webcam", "source": "0", "area_id": room},
    ).json()["id"]
    assert (
        client.patch(f"/departments/{dept}", json={"name": "Workshop"}).status_code
        == 200
    )
    assert client.patch(f"/areas/{room}", json={"name": "East"}).status_code == 200
    assert client.delete(f"/areas/{room}").status_code == 409
    assert client.delete(f"/departments/{dept}").status_code == 409
    source = client.post(
        "/cameras",
        json={"name": "B", "source_type": "webcam", "source": "0"},
    ).json()["id"]
    employee = {"name": "Fixture", "code": "FIX", "department": "", "consent": True}
    assert client.post("/employees", json=employee).status_code == 201
    event_id = record_event(client, source)
    assert (
        client.patch(f"/cameras/{source}/area", json={"area_id": room}).status_code
        == 204
    )

    async def restrict() -> None:
        async with client.app.state.database_sessions.begin() as db:
            await assign(db, manager.org_id, manager.id, {UUID(dept)})

    asyncio.run(restrict())
    assert client.get("/settings/audit").status_code == 404
    assert [g["id"] for g in client.get("/departments").json()] == [dept]
    assert client.get("/events").json() == []
    assert client.get("/employees").json() == []
    assert client.post(f"/events/{event_id}/evidence-url").status_code == 404
    assert (
        client.patch(
            f"/cameras/{key}/area", json={"area_id": str(manager.org_id)}
        ).status_code
        == 404
    )
    assert client.post("/departments", json={"name": "Hidden"}).status_code == 404
    client.app.dependency_overrides[manager_guard] = lambda: other
    writes = [
        ("patch", f"/departments/{dept}", {"name": "Invalid"}),
        ("delete", f"/departments/{dept}", None),
        ("post", f"/departments/{dept}/areas", {"name": "Invalid"}),
        ("patch", f"/areas/{room}", {"name": "Invalid"}),
        ("delete", f"/areas/{room}", None),
        ("patch", f"/cameras/{key}/area", {"area_id": room}),
        ("delete", f"/cameras/{key}", None),
    ]
    for method, path, data in writes:
        assert client.request(method, path, json=data).status_code == 404
    del client.app.dependency_overrides[manager_guard]
    for method, path, data in [
        *writes,
        ("get", "/departments", None),
        ("post", "/departments", {"name": "New"}),
    ]:
        assert (
            client.request(
                method,
                path,
                json=data,
                headers={
                    "Origin": client.app.state.config.frontend_origin,
                    "X-CSRF-Protection": "1",
                },
            ).status_code
            == 401
        )


def test_location_validation_and_deletion(
    workspace: tuple[TestClient, ManagerIdentity, ManagerIdentity],
) -> None:
    client, manager, _ = workspace
    for name in (" ", "a" * 101):
        response = client.post("/departments", json={"name": name})
        assert (
            response.status_code == 422 and name.strip() not in response.text
            if name.strip()
            else response.status_code == 422
        )
    dept = client.post("/departments", json={"name": "South"}).json()["id"]
    room = client.post(f"/departments/{dept}/areas", json={"name": "A"}).json()["id"]
    camera = client.post(
        "/cameras",
        json={"name": "Phone", "source_type": "webcam", "source": "0", "area_id": room},
    ).json()["id"]
    assert client.delete(f"/departments/{dept}").status_code == 409
    assert client.delete(f"/cameras/{camera}").status_code == 204
    assert client.post(f"/cameras/{camera}/live-url").status_code == 404
    assert client.delete(f"/departments/{dept}").status_code == 204
    assert client.delete(f"/departments/{manager.org_id}").status_code == 409
    assert client.delete(f"/areas/{uuid4()}").status_code == 404


def test_camera_deletion_keeps_recorded_history(
    workspace: tuple[TestClient, ManagerIdentity, ManagerIdentity], monkeypatch
) -> None:
    from unittest.mock import AsyncMock

    import httpx

    client, _, _ = workspace
    dept = client.post("/departments", json={"name": "Studio"}).json()["id"]
    room = client.post(f"/departments/{dept}/areas", json={"name": "A"}).json()["id"]
    camera = client.post(
        "/cameras",
        json={"name": "Phone", "source_type": "webcam", "source": "0", "area_id": room},
    ).json()["id"]
    camera_path = f"/cameras/{camera}"
    worker = AsyncMock()
    monkeypatch.setattr("app.services.cameras.call_worker", worker)
    worker.return_value = httpx.Response(200, json={"status": "starting"})
    assert client.post(camera_path + "/start").status_code == 200
    assert client.delete(camera_path).status_code == 409
    worker.return_value = httpx.Response(200, json={"status": "offline"})
    assert client.post(camera_path + "/stop").status_code == 200
    event_id = record_event(client, camera)
    assert client.delete(camera_path).status_code == 204
    assert client.get("/cameras").json() == []
    assert client.post(camera_path + "/start").status_code == 404
    assert client.delete(f"/departments/{dept}").status_code == 204
    assert dept not in {row["id"] for row in client.get("/departments").json()}
    historical = client.get("/departments?include_archived=true").json()
    assert dept in {row["id"] for row in historical}
    assert client.post(f"/departments/{dept}/start").status_code == 404
    assert (
        client.post(
            "/cameras",
            json={
                "name": "New",
                "source_type": "webcam",
                "source": "0",
                "area_id": room,
            },
        ).status_code
        == 404
    )
    assert client.get("/events").json()[0]["event_id"] == event_id


def test_department_delete_can_move_cameras_and_employees(
    workspace: tuple[TestClient, ManagerIdentity, ManagerIdentity], monkeypatch
) -> None:
    from unittest.mock import AsyncMock

    import httpx

    client, _, other = workspace
    original = client.post("/departments", json={"name": "Original"}).json()["id"]
    destination = client.post("/departments", json={"name": "Destination"}).json()["id"]
    room = client.post(f"/departments/{original}/areas", json={"name": "A"}).json()[
        "id"
    ]
    camera = client.post(
        "/cameras",
        json={"name": "Phone", "source_type": "webcam", "source": "0", "area_id": room},
    ).json()["id"]
    employee = {
        "name": "Fixture",
        "code": "FIX",
        "department": "Original",
        "consent": True,
    }
    assert client.post("/employees", json=employee).status_code == 201
    event_id = record_event(client, camera)
    worker = AsyncMock()
    monkeypatch.setattr("app.services.cameras.call_worker", worker)
    monkeypatch.setattr("app.routers.departments.refresh_worker_templates", AsyncMock())
    worker.return_value = httpx.Response(200, json={"status": "starting"})
    assert client.post(f"/cameras/{camera}/start").status_code == 200
    path = f"/departments/{original}"
    assert client.delete(path, params={"move_to": destination}).status_code == 409
    assert client.delete(path, params={"move_to": other.org_id}).status_code == 404
    assert client.get("/employees").json()[0]["department"] == "Original"
    worker.return_value = httpx.Response(200, json={"status": "offline"})
    assert client.post(f"/cameras/{camera}/stop").status_code == 200
    assert client.delete(path, params={"move_to": destination}).status_code == 204
    assert client.get("/employees").json()[0]["department"] == "Destination"
    worker.return_value = httpx.Response(200, json={"status": "starting"})
    assert client.post(f"/cameras/{camera}/start").status_code == 200
    assert worker.await_args.kwargs["payload"]["department_id"] == destination
    event = client.get("/events").json()[0]
    assert event["event_id"] == event_id
    assert event["views"][0]["department_id"] == original


def test_department_start_stop_scope(
    workspace: tuple[TestClient, ManagerIdentity, ManagerIdentity], monkeypatch
) -> None:
    from unittest.mock import AsyncMock

    import httpx

    client, manager, other = workspace
    group = client.post("/departments", json={"name": "Shop"}).json()["id"]
    room = client.post(f"/departments/{group}/areas", json={"name": "Front"}).json()[
        "id"
    ]
    data = {
        "name": "Front A",
        "area_id": room,
        "source_type": "rtsp",
        "source": "rtsp://fixture:private@localhost/stream",
    }
    new_camera = client.post("/cameras", json=data)
    assert new_camera.status_code == 201
    default_area = {**data, "area_id": str(manager.org_id)}
    existing = client.post("/cameras", json={**default_area, "name": "Existing"})
    outside = client.post("/cameras", json={**default_area, "name": "Outside"})
    assert existing.status_code == outside.status_code == 201
    existing_id = existing.json()["id"]
    assert (
        client.patch(f"/cameras/{existing_id}/area", json={"area_id": room}).status_code
        == 204
    )
    keys = {new_camera.json()["id"], existing_id}
    worker = AsyncMock(return_value=httpx.Response(200, json={"status": "starting"}))
    monkeypatch.setattr("app.services.cameras.call_worker", worker)
    path = f"/departments/{group}"
    for action in ("start", "stop"):
        response = client.post(path + "/" + action)
        assert response.status_code == 200 and "private" not in response.text
        assert {c["camera_id"] for c in response.json()["cameras"]} == keys
    assert worker.await_count == 4
    starts = worker.await_args_list[:2]
    assert {call.args[1] for call in starts} == {
        f"/cameras/{key}/start" for key in keys
    }
    assert all(call.kwargs["payload"]["department_id"] == group for call in starts)
    assert client.post(path + "/invalid").status_code == 422
    client.app.dependency_overrides[manager_guard] = lambda: other
    assert client.post(path + "/start").status_code == 404
    del client.app.dependency_overrides[manager_guard]
    assert (
        client.post(
            path + "/stop",
            headers={
                "Origin": client.app.state.config.frontend_origin,
                "X-CSRF-Protection": "1",
            },
        ).status_code
        == 401
    )
