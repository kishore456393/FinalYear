from pathlib import Path
from secrets import token_urlsafe
from tempfile import TemporaryDirectory
from uuid import uuid4

import cv2
import numpy as np
from fastapi.testclient import TestClient
from worker.config import Settings
from worker.main import create_app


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
        writer.write(np.full((96, 128, 3), 90, dtype=np.uint8))
        writer.release()
        preview = client.post(
            "/sources/test",
            json={"source_type": "file", "source": str(video.resolve())},
        )
        assert preview.status_code == 200 and preview.content[:2] == bytes.fromhex(
            "ffd8"
        )
        bad = client.post(
            "/sources/test",
            json={"source_type": "rtsp", "source": "fake-private-source"},
        )
        assert bad.status_code == 422 and "fake-private-source" not in bad.text
        assert client.post("/embed", content=b"invalid image").status_code == 422
        assert client.get("/metrics").json() == {"cameras": {}}
