"""Exercise real YOLO tracking and MJPEG over HTTP using a temporary video fixture."""

import socket
import tempfile
import threading
import time
from pathlib import Path
from secrets import token_urlsafe
from uuid import uuid4

import cv2
import httpx
import numpy as np
import ultralytics
import uvicorn
from worker.config import Settings
from worker.main import create_app


def main() -> None:
    token = token_urlsafe(32)
    settings = Settings(
        inference_service_token=token, api_service_token=token_urlsafe(32)
    )
    with tempfile.TemporaryDirectory() as directory, socket.socket() as sock:
        photo = cv2.imread(
            str(Path(ultralytics.__file__).parent / "assets" / "bus.jpg")
        )
        assert photo is not None, "Ultralytics test photo missing"
        video = Path(directory) / "people.avi"
        sample = cv2.resize(photo, (480, 640))
        writer = cv2.VideoWriter(
            str(video), cv2.VideoWriter_fourcc(*"MJPG"), 10, (480, 640)
        )
        for _ in range(80):
            writer.write(sample)
        writer.release()
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        server = uvicorn.Server(
            uvicorn.Config(create_app(settings), log_level="error", access_log=False)
        )
        thread = threading.Thread(
            target=server.run, kwargs={"sockets": [sock]}, daemon=True
        )
        thread.start()
        key = uuid4()
        try:
            deadline = time.monotonic() + 40
            while not server.started and time.monotonic() < deadline:
                time.sleep(0.1)
            with httpx.Client(
                base_url=f"http://127.0.0.1:{port}",
                headers={"X-Service-Token": token},
                timeout=45,
                trust_env=False,
            ) as client:
                client.post(
                    f"/cameras/{key}/start",
                    json={
                        "source_type": "file",
                        "source": str(video),
                        "org_id": str(uuid4()),
                    },
                ).raise_for_status()
                deadline = time.monotonic() + 120
                while time.monotonic() < deadline:
                    metric = client.get("/metrics").json()["cameras"][str(key)]
                    if metric["frames"] >= 15 and metric["tracks"] > 0:
                        break
                    time.sleep(0.25)
                else:
                    raise RuntimeError(
                        "No tracked person in recorded input. Last metrics: "
                        + str(metric)
                    )
                with client.stream("GET", f"/cameras/{key}/mjpeg") as response:
                    response.raise_for_status()
                    data = bytearray()
                    for part in response.iter_bytes():
                        data.extend(part)
                        start = data.find(bytes.fromhex("ffd8"))
                        end = data.find(bytes.fromhex("ffd9"))
                        if start >= 0 and end > start:
                            break
                    image = cv2.imdecode(
                        np.frombuffer(data[start : end + 2], dtype=np.uint8),
                        cv2.IMREAD_COLOR,
                    )
                    assert image is not None and image.shape[:2] == sample.shape[:2]
                    color = image.astype(float)
                    # Look for the green bounding box or gold keypoints on the streamed frame.
                    overlay = (
                        np.linalg.norm(color - np.array([124, 220, 175]), axis=2) < 20
                    )
                    assert overlay.sum() > 50, (
                        "No track annotation in the streamed JPEG"
                    )
                client.post(f"/cameras/{key}/stop").raise_for_status()
                print("Recorded video stream passed.", metric)
        finally:
            server.should_exit = True
            thread.join(15)


if __name__ == "__main__":
    main()
