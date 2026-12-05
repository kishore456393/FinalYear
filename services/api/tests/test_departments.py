import asyncio
from uuid import UUID, uuid4

from fastapi.testclient import TestClient

from app.commands.manager_departments import assign
from app.core.workspace import manager_guard
from app.services.auth import ManagerIdentity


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
    assert client.post("/settings/demo-data").status_code == 200
    event = client.get("/events").json()[0]
    assert (
        client.patch(
            f"/cameras/{event['camera_id']}/area", json={"area_id": room}
        ).status_code
        == 204
    )

    async def restrict() -> None:
        async with client.app.state.database_sessions.begin() as db:
            await assign(db, manager.org_id, manager.id, {UUID(dept)})

    asyncio.run(restrict())
    assert [g["id"] for g in client.get("/departments").json()] == [dept]
    assert client.get("/events").json() == []
    assert client.get("/employees").json() == []
    assert client.post(f"/events/{event['event_id']}/evidence-url").status_code == 404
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
    assert client.delete(f"/areas/{room}").status_code == 204
    assert client.delete(f"/departments/{dept}").status_code == 204
    assert client.delete(f"/departments/{manager.org_id}").status_code == 409
    assert client.delete(f"/areas/{uuid4()}").status_code == 404
