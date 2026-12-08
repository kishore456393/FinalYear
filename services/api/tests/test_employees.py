from unittest.mock import AsyncMock
from uuid import UUID

import httpx
from fastapi.testclient import TestClient
from pytest import MonkeyPatch

from app.core.workspace import manager_guard
from app.services.auth import ManagerIdentity

Workspace = tuple[TestClient, ManagerIdentity, ManagerIdentity]
DATA = {
    "code": "e01",
    "name": "Sample Volunteer",
    "department": "Research",
    "consent": True,
}


def test_edit_conflicting_code_keeps_saved_details(
    workspace: Workspace, monkeypatch: MonkeyPatch
) -> None:
    client, _, _ = workspace
    monkeypatch.setattr("app.routers.employees.refresh_worker_templates", AsyncMock())
    key = client.post("/employees", json=DATA).json()["id"]
    other = client.post("/employees", json={**DATA, "code": "e02"}).json()["id"]
    edit = {
        **DATA,
        "name": "Updated",
        "department": "Operations",
        "code": "e03",
        "consent": False,
        "is_active": True,
    }
    assert client.patch(f"/employees/{key}", json=edit).status_code == 200
    assert (
        client.patch(
            f"/employees/{other}", json={**DATA, "code": "e02", "is_active": False}
        ).status_code
        == 200
    )
    conflict = client.patch(
        f"/employees/{key}", json={**edit, "code": " e02 ", "name": "Rejected"}
    )
    assert conflict.status_code == 409
    assert conflict.json() == {"detail": "Employee code is already in use."}
    saved = next(item for item in client.get("/employees").json() if item["id"] == key)
    assert (saved["name"], saved["department"], saved["code"], saved["consent"]) == (
        "Updated",
        "Operations",
        "E03",
        False,
    )


def test_remove_and_readd_capture(
    workspace: Workspace, monkeypatch: MonkeyPatch
) -> None:
    client, manager, other = workspace
    worker = AsyncMock(
        return_value=httpx.Response(
            200, json={"embedding": [0.125] * 512, "quality": 0.9, "face_count": 1}
        )
    )
    monkeypatch.setattr("app.services.employees.call_worker", worker)
    key = client.post("/employees", json=DATA).json()["id"]
    path = f"/employees/{key}/enroll/front"
    headers = {"content-type": "image/jpeg"}
    service = {
        "X-Service-Token": client.app.state.config.api_service_token.get_secret_value()
    }
    assert client.post(path, content=b"fixture", headers=headers).status_code == 200
    assert client.get("/employees").json()[0]["captures"] == [
        {"pose": "front", "quality": 0.9}
    ]
    client.app.dependency_overrides[manager_guard] = lambda: other
    assert client.delete(path).status_code == 404
    client.app.dependency_overrides[manager_guard] = lambda: manager
    worker.reset_mock()
    assert client.delete(path).status_code == 204
    worker.assert_awaited_once_with(
        client.app.state.config, f"/templates/refresh/{manager.org_id}"
    )
    assert client.get("/internal/embeddings", headers=service).json()["templates"] == []
    assert client.get("/employees").json()[0]["captures"] == []
    assert client.post(path, content=b"fixture", headers=headers).status_code == 200
    assert (
        len(client.get("/internal/embeddings", headers=service).json()["templates"])
        == 1
    )


def test_directory_enrollment_withdrawal_and_isolation(
    workspace: Workspace, monkeypatch: MonkeyPatch
) -> None:
    client, first, other = workspace
    response = client.post("/employees", json=DATA)
    assert response.status_code == 201
    key = response.json()["id"]
    assert UUID(key)
    assert client.post("/employees", json=DATA).status_code == 409
    assert client.post("/employees", json={**DATA, "consent": False}).status_code == 422
    image_headers = {"content-type": "image/jpeg"}
    result = httpx.Response(
        200, json={"embedding": [0.125] * 512, "quality": 0.9, "face_count": 1}
    )
    monkeypatch.setattr(
        "app.services.employees.call_worker", AsyncMock(return_value=result)
    )
    path = f"/employees/{key}/enroll/front"
    response = client.post(path, content=b"synthetic test input", headers=image_headers)
    assert response.json() == {"pose": "front", "quality": 0.9}
    worker_headers = {
        "X-Service-Token": client.app.state.config.api_service_token.get_secret_value()
    }
    feed = client.get("/internal/embeddings", headers=worker_headers)
    template = feed.json()["templates"][0]
    assert set(template) == {"employee_id", "code", "name", "ciphertext"}
    assert template["employee_id"] == key
    assert template["code"] == DATA["code"].upper()
    assert feed.headers["cache-control"] == "private, no-store"
    assert client.get("/employees").json()[0]["poses"] == ["front"]
    renamed = {**DATA, "name": "Renamed Volunteer", "is_active": True}
    assert client.patch(f"/employees/{key}", json=renamed).status_code == 200
    assert client.get("/employees").json()[0]["name"] == "Renamed Volunteer"
    update = {**DATA, "is_active": True, "consent": False}
    client.app.dependency_overrides[manager_guard] = lambda: other
    assert client.get("/employees").json() == []
    other_employee = client.post("/employees", json=DATA)
    assert other_employee.status_code == 201
    assert client.patch(f"/employees/{key}", json=update).status_code == 404
    assert client.delete(f"/employees/{key}").status_code == 404
    assert client.post(path, content=b"x", headers=image_headers).status_code == 404
    client.app.dependency_overrides[manager_guard] = lambda: first
    assert client.patch(f"/employees/{key}", json=update).json()["poses"] == []
    assert (
        client.get("/internal/embeddings", headers=worker_headers).json()["templates"]
        == []
    )
    assert client.post(path, content=b"x", headers=image_headers).status_code == 409
    assert client.post("/employees/identify", content=b"x").status_code == 415
    assert client.patch(f"/employees/{key}", json=renamed).status_code == 200
    assert client.post(path, content=b"x", headers=image_headers).status_code == 200
    assert client.delete(f"/employees/{key}").status_code == 204
    assert client.get("/employees").json() == []
    assert (
        client.get("/internal/embeddings", headers=worker_headers).json()["templates"]
        == []
    )
    assert client.patch(f"/employees/{key}", json=renamed).status_code == 404
    replacement = client.post("/employees", json=DATA)
    assert replacement.status_code == 201
    assert replacement.json()["id"] != key
    client.app.dependency_overrides[manager_guard] = lambda: other
    assert client.get("/employees").json()[0]["id"] == other_employee.json()["id"]
    del client.app.dependency_overrides[manager_guard]
    assert client.get("/employees").status_code == 401
    assert client.post("/employees", json=DATA).status_code == 403
