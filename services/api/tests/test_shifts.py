from uuid import uuid4

from fastapi.testclient import TestClient

from app.core.workspace import manager_guard
from app.services.auth import ManagerIdentity


def test_roster_scope_validation_and_conflict(
    workspace: tuple[TestClient, ManagerIdentity, ManagerIdentity],
) -> None:
    client, manager, other = workspace
    employee = client.post(
        "/employees", json={"name": "Fixture", "code": "SYN", "consent": True}
    ).json()["id"]
    path = f"/departments/{manager.org_id}/roster"
    data = {
        "station_id": str(uuid4()),
        "employee_id": employee,
        "starts_at": "2026-01-01T09:00:00Z",
        "ends_at": "2026-01-01T17:00:00Z",
    }
    first = client.post(path, json=data)
    assert first.status_code == 201
    key = first.json()["id"]
    assert client.post(path, json=data).status_code == 409
    assert client.get(path).json()[0]["employee_id"] == employee
    assert (
        client.post(path, json={**data, "ends_at": data["starts_at"]}).status_code
        == 422
    )
    assert client.delete(path + "/invalid").status_code == 422
    client.app.dependency_overrides[manager_guard] = lambda: other
    for method, url, body in [
        ("get", path, None),
        ("post", path, data),
        ("delete", path + "/" + key, None),
    ]:
        assert client.request(method, url, json=body).status_code == 404
    del client.app.dependency_overrides[manager_guard]
    for method, url, body in [
        ("get", path, None),
        ("post", path, data),
        ("delete", path + "/" + key, None),
    ]:
        assert (
            client.request(
                method,
                url,
                json=body,
                headers={
                    "Origin": client.app.state.config.frontend_origin,
                    "X-CSRF-Protection": "1",
                },
            ).status_code
            == 401
        )
    client.app.dependency_overrides[manager_guard] = lambda: manager
    assert client.delete(path + "/" + key).status_code == 204
