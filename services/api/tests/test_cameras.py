from uuid import uuid4

from fastapi.testclient import TestClient

from app.core.workspace import manager_guard
from app.services.auth import ManagerIdentity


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
