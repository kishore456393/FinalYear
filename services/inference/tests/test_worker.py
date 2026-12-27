import struct
from pathlib import Path
from secrets import token_urlsafe
from tempfile import TemporaryDirectory
from uuid import uuid4

import cv2
import httpx
import numpy as np
import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from worker.config import Settings
from worker.events import Session, fetch_feed
from worker.main import create_app
from worker.vision import Faces, Track


def test_worker_reads_encrypted_templates_only_for_its_org(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    org = uuid4()
    key = Fernet.generate_key()
    config = Settings(
        inference_service_token=token_urlsafe(32),
        api_service_token=token_urlsafe(32),
        embedding_encryption_key=key.decode(),
    )
    vector = (0.125,) * 512
    encrypted = Fernet(key).encrypt(struct.pack("<512f", *vector)).decode()
    body = {
        "org_id": str(org),
        "templates": [{"ciphertext": encrypted}],
        "thresholds": {},
    }
    transport = httpx.MockTransport(lambda _: httpx.Response(200, json=body))
    client = httpx.Client
    monkeypatch.setattr(
        httpx, "Client", lambda **kwargs: client(transport=transport, **kwargs)
    )
    assert fetch_feed(config, org)["templates"] == [{"embedding": vector}]
    with pytest.raises(ValueError, match="Organization mismatch"):
        fetch_feed(config, uuid4())
    body["templates"][0]["ciphertext"] = (
        Fernet(Fernet.generate_key()).encrypt(b"fixture").decode()
    )
    with pytest.raises(ValueError, match="Invalid encrypted template"):
        fetch_feed(config, org)


def test_private_endpoints_and_file_preview() -> None:
    token = token_urlsafe(32)
    config = Settings(
        inference_service_token=token, api_service_token=token_urlsafe(32)
    )
    key = uuid4()
    with TestClient(create_app(config)) as client, TemporaryDirectory() as directory:
        for method, path in [
            ("GET", "/health"),
            ("GET", "/metrics"),
            ("POST", "/embed"),
            ("POST", "/sources/test"),
            ("POST", f"/cameras/{key}/start"),
            ("POST", f"/cameras/{key}/stop"),
            ("GET", f"/cameras/{key}/mjpeg"),
        ]:
            assert client.request(method, path, json={}).status_code == 401
        client.headers["X-Service-Token"] = token
        assert client.get("/health").json() == {"status": "ok"}
        video = Path(directory) / "sample.avi"
        writer = cv2.VideoWriter(
            str(video), cv2.VideoWriter_fourcc(*"MJPG"), 10, (128, 96)
        )
        frame = np.broadcast_to(
            ((np.arange(128) // 4 % 2) * 255).astype(np.uint8)[None, :, None],
            (96, 128, 3),
        )
        writer.write(frame.copy())
        writer.release()
        preview = client.post(
            "/sources/test",
            json={"source_type": "file", "source": str(video.resolve())},
        )
        assert preview.status_code == 200 and preview.content[:2] == bytes.fromhex(
            "ffd8"
        )
        decoded = cv2.imdecode(
            np.frombuffer(preview.content, dtype=np.uint8), cv2.IMREAD_COLOR
        )
        assert decoded[48, 65, 0] < 10
        assert decoded[48, 69, 0] > 245
        bad = client.post(
            "/sources/test",
            json={"source_type": "rtsp", "source": "fake-private-source"},
        )
        assert bad.status_code == 422 and "fake-private-source" not in bad.text
        assert client.post("/embed", content=b"invalid image").status_code == 422
        assert client.get("/metrics").json() == {"cameras": {}}


def test_live_identity_grace_refresh_expiry_and_revocation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from test_rules import CONFIG

    config = Settings(
        inference_service_token=token_urlsafe(32), api_service_token=token_urlsafe(32)
    )
    feed = {
        "thresholds": {
            **CONFIG,
            "face_match_threshold": 0.35,
            "face_unverified_seconds": 6,
        },
        "templates": [
            {
                "employee_id": "a",
                "code": "EMP-01",
                "name": "Fixture A",
                "embedding": [1, 0],
            },
            {"employee_id": "b", "name": "Fixture B", "embedding": [0, 1]},
        ],
    }
    monkeypatch.setattr("worker.events.fetch_feed", lambda *_: feed)
    faces = Faces(config)
    vector = [1, 0]

    def embed(_frame: np.ndarray) -> tuple[list[float], float]:
        if not any(vector):
            raise ValueError("Synthetic missing face")
        return vector, 1.0

    monkeypatch.setattr(faces, "embed", embed)
    session = Session(config, uuid4(), faces)
    track = Track(1, (0, 0, 8, 8), [None] * 17, 0.9)
    frame = np.zeros((8, 8, 3), dtype=np.uint8)

    def labels(now: float, *tracks: Track) -> dict[int, str]:
        return session.analyze(now, frame, list(tracks), None)[0]

    assert labels(0, track) == labels(1, track) == {}
    assert labels(2, track) == {1: "EMP-01 - Fixture A"}
    assert labels(3) == {}
    assert labels(4, track) == {1: "EMP-01 - Fixture A"}
    assert labels(5, track) == {1: "EMP-01 - Fixture A"}
    vector[:] = [0, 0]
    for now in range(6, 11):
        assert labels(now, track) == {1: "EMP-01 - Fixture A"}
    assert labels(11, track) == {}

    vector[:] = [1, 0]
    for now in (12, 13, 14):
        labels(now, track)
    assert labels(15, track) == {1: "EMP-01 - Fixture A"}
    vector[:] = [0, 1]
    assert labels(17, track) == {}
    for now in (18, 19, 20):
        labels(now, track)
    assert labels(21, track) == {1: "Fixture B"}
    feed["templates"] = feed["templates"][:1]
    session.refresh_at = 0
    assert labels(22, track) == {}


def test_camera_matches_only_department_and_unassigned_templates(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = Settings(
        inference_service_token=token_urlsafe(32), api_service_token=token_urlsafe(32)
    )
    org, department, other = uuid4(), uuid4(), uuid4()
    faces = Faces(config)
    monkeypatch.setattr(faces, "embed", lambda _: ([1, 0], 1.0))
    thresholds = {"face_match_threshold": 0.35}
    templates = [
        {
            "employee_id": "local",
            "name": "Fixture",
            "embedding": [1, 0.1],
            "department_id": str(department),
        },
        {
            "employee_id": "foreign",
            "name": "Other",
            "embedding": [1, 0],
            "department_id": str(other),
        },
        {
            "employee_id": "shared",
            "name": "Shared",
            "embedding": [0, 1],
            "department_id": str(org),
        },
    ]
    monkeypatch.setattr(
        "worker.events.fetch_feed",
        lambda *_: {"thresholds": thresholds, "templates": templates},
    )
    monkeypatch.setattr("worker.events.Rules.step", lambda *_: [])
    session = Session(config, org, faces, department)
    track = Track(1, (0, 0, 8, 8), [None] * 17, 0.9)
    frame = np.zeros((8, 8, 3), dtype=np.uint8)
    for index in range(config.identity_votes):
        labels, _ = session.analyze(index * config.sample_seconds, frame, [track], None)
    assert labels == {1: "Fixture"}
    assert {item["employee_id"] for item in session.templates} == {"local", "shared"}

    templates[0]["department_id"] = str(other)
    session.refresh_at = 0
    labels, _ = session.analyze(
        config.identity_votes * config.sample_seconds, frame, [track], None
    )
    assert labels == {}


def test_quality_counts_and_partner_event(monkeypatch: pytest.MonkeyPatch) -> None:
    from types import SimpleNamespace

    from test_rules import CONFIG
    from worker.rules import Trigger

    settings = Settings(
        inference_service_token=token_urlsafe(32),
        api_service_token=token_urlsafe(32),
        quality_window_samples=2,
    )
    faces = Faces(settings)
    sample = SimpleNamespace(
        bbox=(0, 0, 20, 20), det_score=0.9, normed_embedding=np.array([1, 0])
    )
    found = [sample]
    monkeypatch.setitem(
        faces.__dict__, "analyzer", SimpleNamespace(get=lambda _: found)
    )
    session = Session(settings, uuid4(), faces)
    session.refresh_at = float("inf")
    session.templates = [{"employee_id": "p", "name": "Example", "embedding": [1, 0]}]
    session.thresholds = {**CONFIG, "face_match_threshold": 0.35}
    frame = np.zeros((80, 80, 3), dtype=np.uint8)
    track = Track(1, (0, 0, 80, 80), [None] * 17, 0.9)
    session.analyze(0, frame, [track], None)
    assert list(session.quality) == ["small"]
    sample.bbox = (0, 0, 72, 72)
    session.analyze(1, frame, [track], None)
    found.clear()
    other = Track(2, (0, 0, 80, 80), [None] * 17, 0.9)
    session.analyze(2, frame, [track], None)
    assert list(session.quality) == ["blurred", "missing"]
    session.analyze(3, frame, [track, other], None)
    session.ids.tracks[2].employee = "p"
    payload = session.event(uuid4(), Trigger("extended_interaction", track, 90, 2))
    assert payload["employee_id"] is None and payload["partner_id"] == "p"
    assert payload["threshold_seconds"] == CONFIG["interaction_seconds"]
