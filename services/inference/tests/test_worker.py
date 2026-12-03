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
from worker.events import fetch_feed
from worker.main import create_app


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


import struct
