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
    person = {"name": "Second", "code": "B", "consent": True}
    partner = client.post("/employees", json=person).json()["id"]
    data.update(partner_id=partner, threshold_seconds=90)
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
    assert (
        rows[0]["partner_identity"] == "Second" and rows[0]["threshold_seconds"] == 90
    )
    path = "/events/" + data["event_id"]
    rejected = client.patch(
        path, json={"status": "rejected", "rejection_reason": "wrong_activity"}
    ).json()
    assert rejected["rejection_reason"] == "wrong_activity"
    assert any(
        entry["action"] == "event.review.rejected"
        for entry in client.get("/settings/audit").json()
    )
    assert (
        client.patch(
            "/employees/" + partner,
            json={**person, "is_active": True, "consent": False},
        ).status_code
        == 200
    )
    assert client.get("/events").json()[0]["partner_identity"] is None
    assert (
        client.patch(path, json={"status": "confirmed"}).json()["status"] == "confirmed"
    )
    assert client.get("/events").json()[0]["rejection_reason"] is None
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
    assert client.get("/settings/audit").json() == []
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


def test_bulk_delete_clears_all_alert_statuses_in_one_organization(
    workspace: tuple[TestClient, ManagerIdentity, ManagerIdentity],
) -> None:
    client, first, other = workspace
    assert client.post("/settings/demo-data").json() == {"added": 24}
    path = "/events/" + client.get("/events").json()[0]["event_id"]
    assert client.patch(path, json={"status": "confirmed"}).status_code == 200
    ticket = client.post(path + "/evidence-url").json()["url"].removeprefix("/api")
    assert client.get(ticket).status_code == 200
    client.app.dependency_overrides[manager_guard] = lambda: other
    assert client.delete("/events").json() == {"deleted": 0}
    assert client.post("/settings/demo-data").json() == {"added": 24}

    del client.app.dependency_overrides[manager_guard]
    headers = {
        "Origin": client.app.state.config.frontend_origin,
        "X-CSRF-Protection": "1",
    }
    assert client.delete("/events", headers=headers).status_code == 401
    assert (
        client.delete("/events", headers={"Origin": headers["Origin"]}).status_code
        == 403
    )
    client.app.dependency_overrides[manager_guard] = lambda: first
    assert len(client.get("/events").json()) == 24
    response = client.delete("/events")
    assert response.status_code == 200
    assert response.json() == {"deleted": 24}
    assert client.get("/events").json() == []
    assert client.get(ticket).status_code == 404
    assert client.post(path + "/evidence-url").status_code == 404
    assert client.delete("/events").json() == {"deleted": 0}
    client.app.dependency_overrides[manager_guard] = lambda: other
    assert len(client.get("/events").json()) == 24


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


def test_fusion_keeps_both_replay_ids_and_serves_best_view(
    workspace: tuple[TestClient, ManagerIdentity, ManagerIdentity],
) -> None:
    client, _, _ = workspace
    headers = {
        "X-Service-Token": client.app.state.config.api_service_token.get_secret_value()
    }
    station = str(uuid4())
    cameras = [
        client.post(
            "/cameras",
            json={
                "name": name,
                "mode": "single",
                "station_id": station,
                "source_type": "webcam",
                "source": "0",
            },
        ).json()["id"]
        for name in ("Front", "Side")
    ]
    stamp = datetime.now(UTC).isoformat()
    views = [
        {
            "event_id": str(uuid4()),
            "camera_id": key,
            "started_at": stamp,
            "rule_fired_at": stamp,
            "ended_at": stamp,
            "activity": "resting",
            "confidence": 0.7,
            "clarity_score": score,
        }
        for key, score in zip(cameras, (0.2, 0.9), strict=True)
    ]
    images = [b"\xff\xd8\xfflow\xff\xd9", b"\xff\xd8\xffhigh\xff\xd9"]
    for i in (0, 1, 0, 1):
        response = client.post(
            "/internal/events",
            headers=headers,
            data={"event": json.dumps(views[i])},
            files={"snapshot": ("test.jpg", images[i], "image/jpeg")},
        )
        assert response.json() == {"event_id": views[0]["event_id"]}
    rows = client.get("/events").json()
    assert len(rows) == 1 and rows[0]["camera_id"] == cameras[1]
    grant = client.post(f"/events/{views[0]['event_id']}/evidence-url").json()["url"]
    assert client.get(grant.removeprefix("/api")).content == images[1]
    assert len(rows[0]["views"]) == 2
    primary, supporting = rows[0]["views"]
    assert primary["is_primary"] and primary["view_id"] == views[1]["event_id"]
    assert not supporting["is_primary"] and supporting["camera_id"] == cameras[0]
    path = "/events/views/" + supporting["view_id"] + "/evidence-url"
    ticket = client.post(path).json()["url"].removeprefix("/api")
    assert client.get(ticket).content == images[0]
    assert client.post("/events/views/invalid/evidence-url").status_code == 422
    assert client.get("/media/view/invalid?ticket=fixture").status_code == 422
    client.app.dependency_overrides[manager_guard] = lambda: workspace[2]
    assert client.post(path).status_code == 404
    assert client.get(ticket).status_code == 404
    del client.app.dependency_overrides[manager_guard]
    assert client.get(ticket).status_code == 401
    assert (
        client.post(
            path,
            headers={
                "Origin": client.app.state.config.frontend_origin,
                "X-CSRF-Protection": "1",
            },
        ).status_code
        == 401
    )


def test_camera_modes_control_fusion(
    workspace: tuple[TestClient, ManagerIdentity, ManagerIdentity],
) -> None:
    client, _, _ = workspace
    cameras = [
        client.post(
            "/cameras",
            json={"name": mode, "source_type": "webcam", "source": "0", "mode": mode},
        ).json()["id"]
        for mode in ("single", "several")
    ]
    employee = client.post(
        "/employees", json={"code": "SYN", "name": "Synthetic", "consent": True}
    ).json()["id"]
    headers = {
        "X-Service-Token": client.app.state.config.api_service_token.get_secret_value()
    }
    now = datetime.now(UTC).isoformat()
    station = str(uuid4())

    def send(camera: str, identity: str | None) -> str:
        data = {
            "event_id": str(uuid4()),
            "camera_id": camera,
            "station_id": station,
            "employee_id": identity,
            "activity": "resting",
            "started_at": now,
            "ended_at": now,
            "rule_fired_at": now,
            "confidence": 0.8,
        }
        response = client.post(
            "/internal/events",
            headers=headers,
            data={"event": json.dumps(data)},
            files={
                "snapshot": (
                    "fixture.jpg",
                    b"\xff\xd8\xfffixture\xff\xd9",
                    "image/jpeg",
                )
            },
        )
        assert response.status_code == 200
        return response.json()["event_id"]

    unidentified = {
        send(cameras[0], None),
        send(cameras[1], None),
        send(cameras[1], None),
    }
    assert len(unidentified) == 3
    rows = client.get("/events").json()
    assert all(
        r["severity"] == "needs_review" for r in rows if r["camera_id"] == cameras[1]
    )
    assert send(cameras[0], employee) == send(cameras[1], employee)


def test_event_body_limit_before_form_parsing(
    workspace: tuple[TestClient, ManagerIdentity, ManagerIdentity],
) -> None:
    client, _, _ = workspace
    config = client.app.state.config
    headers = {"X-Service-Token": config.api_service_token.get_secret_value()}
    limit = config.max_image_bytes + config.event_overhead_bytes
    for content in (b"x" * (limit + 1), iter([b"x" * limit, b"x"])):
        response = client.post("/internal/events", headers=headers, content=content)
        assert response.status_code == 413
    assert client.get("/events").json() == []
