import json
from datetime import UTC, datetime
from uuid import uuid4

from fastapi.testclient import TestClient

from app.core.workspace import manager_guard
from app.services.auth import ManagerIdentity


def test_ingest_retry_review_evidence_and_org(
    workspace: tuple[TestClient, ManagerIdentity, ManagerIdentity],
) -> None:
    client, first, other = workspace
    worker = {
        "X-Service-Token": client.app.state.config.api_service_token.get_secret_value()
    }
    saved = client.post(
        "/cameras", json={"name": "Fixture", "source_type": "webcam", "source": "0"}
    ).json()
    now = datetime.now(UTC).isoformat()
    data = {
        "event_id": str(uuid4()),
        "camera_id": saved["id"],
        "started_at": now,
        "ended_at": now,
        "rule_fired_at": now,
        "activity": "extended_interaction",
        "confidence": 0.9,
    }
    payload = {"event": json.dumps(data)}
    files = {
        "snapshot": ("fixture.jpg", b"\xff\xd8\xff\xe0fixture\xff\xd9", "image/jpeg")
    }
    assert client.get("/internal/embeddings").status_code == 401
    assert client.post("/internal/events", data=payload, files=files).status_code == 401
    assert client.get("/internal/embeddings", headers=worker).json()["org_id"] == str(
        first.org_id
    )
    for _ in range(2):
        assert client.post(
            "/internal/events", data=payload, files=files, headers=worker
        ).json() == {"event_id": data["event_id"]}
    rows = client.get("/events").json()
    assert (
        len(rows) == 1
        and rows[0]["severity"] == "needs_review"
        and "snapshot_key" not in rows[0]
    )
    path = "/events/" + data["event_id"]
    assert (
        client.patch(path, json={"status": "confirmed"}).json()["status"] == "confirmed"
    )
    grant = client.post(path + "/evidence-url").json()["url"].removeprefix("/api")
    assert client.get(grant).content == files["snapshot"][1]
    invalid = {**data, "camera_id": str(uuid4())}
    assert (
        client.post(
            "/internal/events",
            data={"event": json.dumps(invalid)},
            files=files,
            headers=worker,
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/internal/events", data={"event": "{}"}, files=files, headers=worker
        ).status_code
        == 422
    )
    assert (
        client.patch("/settings", json={"phone_k": 20, "phone_m": 3}).status_code == 422
    )
    client.app.dependency_overrides[manager_guard] = lambda: other
    assert client.get("/events").json() == []
    assert client.post(path + "/evidence-url").status_code == 404
    assert client.patch(path, json={"status": "rejected"}).status_code == 404
    assert client.get(grant).status_code == 404
    assert client.delete(path).status_code == 404
    client.app.dependency_overrides[manager_guard] = lambda: first
    assert client.delete(path).status_code == 204
    assert client.get(grant).status_code == 404
    assert client.post(path + "/evidence-url").status_code == 404
    assert client.post(
        "/internal/events", data=payload, files=files, headers=worker
    ).json() == {"event_id": data["event_id"]}
    assert client.get("/events").json() == []
    del client.app.dependency_overrides[manager_guard]
    assert client.get("/events").status_code == 401
    assert client.get(grant).status_code == 401


def test_demo_data_repeatable_and_labelled(
    workspace: tuple[TestClient, ManagerIdentity, ManagerIdentity],
) -> None:
    client, _, _ = workspace
    assert client.post("/settings/demo-data").json() == {"added": 24}
    assert client.post("/settings/demo-data").json() == {"added": 0}
    rows = client.get("/events").json()
    assert all(e["synthetic"] for e in rows)
    assert any(e["identity"].startswith("Demo") for e in rows)


def test_identity_grace_setting_persists_and_reaches_worker(
    workspace: tuple[TestClient, ManagerIdentity, ManagerIdentity],
) -> None:
    client, _, other = workspace
    assert client.get("/settings").json()["face_unverified_seconds"] == 15
    assert (
        client.patch("/settings", json={"face_unverified_seconds": 2}).status_code
        == 422
    )
    assert (
        client.patch("/settings", json={"face_unverified_seconds": 20}).status_code
        == 200
    )
    assert client.get("/settings").json()["face_unverified_seconds"] == 20
    worker = {
        "X-Service-Token": client.app.state.config.api_service_token.get_secret_value()
    }
    response = client.get("/internal/embeddings", headers=worker)
    assert response.json()["thresholds"]["face_unverified_seconds"] == 20
    client.app.dependency_overrides[manager_guard] = lambda: other
    assert client.get("/settings").json()["face_unverified_seconds"] == 15
