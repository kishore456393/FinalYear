"""Run against a fresh disposable database on the test-only loopback port."""

import base64
import os
import re
import subprocess
import tempfile
import time
from pathlib import Path
from secrets import token_urlsafe

import cv2
import httpx
import ultralytics

ROOT = Path(__file__).resolve().parents[3]


def wait_for(client: httpx.Client, path: str) -> None:
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        try:
            if client.get(path).is_success:
                return
        except httpx.HTTPError:
            pass
        time.sleep(0.25)
    raise RuntimeError("Timed out waiting for " + path)


def main() -> None:
    api_dir = ROOT / "services/api"
    inf_dir = ROOT / "services/inference"
    database = os.environ.get("DEMO_TEST_DATABASE", "fixture")
    if not re.fullmatch(r"fixture(?:_[a-z0-9]+)?", database):
        raise ValueError("Use an empty fixture database.")
    with tempfile.TemporaryDirectory() as temp:
        env = {
            **os.environ,
            "DATABASE_URL": f"postgresql+asyncpg://fixture:disposable-local-fixture@127.0.0.1:54983/{database}",
            "REDIS_URL": "redis://127.0.0.1/0",
            "COOKIE_SECURE": "false",
            "APP_ENV": "test",
            "JWT_SECRET": token_urlsafe(40),
            "SETUP_TOKEN": token_urlsafe(40),
            "API_SERVICE_TOKEN": token_urlsafe(40),
            "INFERENCE_SERVICE_TOKEN": token_urlsafe(40),
            "EMBEDDING_ENCRYPTION_KEY": base64.urlsafe_b64encode(
                os.urandom(32)
            ).decode(),
            "EVIDENCE_DIR": temp,
            "INFERENCE_URL": "http://127.0.0.1:18401",
            "API_URL": "http://127.0.0.1:18400",
            "FRONTEND_ORIGIN": "http://localhost:3000",
            "YOLO_CONFIG_DIR": str(inf_dir / "data"),
            "YOLO_OFFLINE": "true",
        }
        py = api_dir / ".venv/Scripts/python.exe"
        subprocess.run(
            [py, "-m", "alembic", "upgrade", "head"], env=env, cwd=api_dir, check=True
        )
        frame = cv2.imread(str(Path(ultralytics.__file__).parent / "assets/bus.jpg"))
        sample = Path(temp) / "scene.avi"
        writer = cv2.VideoWriter(
            str(sample), cv2.VideoWriter_fourcc(*"MJPG"), 10, (480, 640)
        )
        for _ in range(180):
            writer.write(cv2.resize(frame, (480, 640)))
        writer.release()
        processes = []
        try:
            for cwd, port, app in [
                (api_dir, 18400, "app.main:create_app"),
                (inf_dir, 18401, "worker.main:create_app"),
            ]:
                processes.append(
                    subprocess.Popen(
                        [
                            cwd / ".venv/Scripts/python.exe",
                            "-m",
                            "uvicorn",
                            app,
                            "--factory",
                            "--host",
                            "127.0.0.1",
                            "--port",
                            str(port),
                            "--no-access-log",
                        ],
                        cwd=cwd,
                        env=env,
                    )
                )
            with (
                httpx.Client(
                    base_url=env["API_URL"],
                    trust_env=False,
                    timeout=30,
                    headers={
                        "Origin": env["FRONTEND_ORIGIN"],
                        "X-CSRF-Protection": "1",
                    },
                ) as browser,
                httpx.Client(
                    base_url=env["INFERENCE_URL"],
                    trust_env=False,
                    headers={"X-Service-Token": env["INFERENCE_SERVICE_TOKEN"]},
                ) as worker,
            ):
                wait_for(browser, "/health")
                wait_for(worker, "/health")
                credentials = {
                    "email": "fixture@example.test",
                    "password": token_urlsafe(32),
                }
                browser.post(
                    "/auth/setup", json={**credentials, "token": env["SETUP_TOKEN"]}
                ).raise_for_status()
                browser.post("/auth/login", json=credentials).raise_for_status()
                browser.patch(
                    "/settings",
                    json={"inactivity_seconds": 1, "interaction_seconds": 2},
                ).raise_for_status()
                created = browser.post(
                    "/cameras",
                    json={
                        "name": "Recorded fixture",
                        "source_type": "file",
                        "source": str(sample),
                    },
                )
                created.raise_for_status()
                key = created.json()["id"]
                browser.post(f"/cameras/{key}/start").raise_for_status()
                deadline = time.monotonic() + 120
                while time.monotonic() < deadline:
                    result = browser.get("/events")
                    result.raise_for_status()
                    rows = result.json()
                    if rows:
                        break
                    time.sleep(0.3)
                else:
                    raise RuntimeError("No persisted event from recorded video.")
                row = rows[0]
                grant = browser.post("/events/" + row["event_id"] + "/evidence-url")
                grant.raise_for_status()
                media = browser.get(grant.json()["url"].removeprefix("/api"))
                media.raise_for_status()
                assert media.content.startswith(bytes.fromhex("ffd8ff"))
                assert row["camera_id"] == key and row["synthetic"] is False
                live = browser.post(f"/cameras/{key}/live-url")
                live.raise_for_status()
                times = []
                reserved = []
                tail = b""
                marker = b"--frame\r\n"
                with browser.stream(
                    "GET", live.json()["url"].removeprefix("/api")
                ) as stream:
                    stream.raise_for_status()
                    for chunk in stream.iter_bytes():
                        packet = tail + chunk
                        times.extend([time.perf_counter()] * packet.count(marker))
                        tail = packet[-(len(marker) - 1) :]
                        if len(times) % 10 == 1:
                            reserved.append(
                                worker.get("/metrics").json()["cameras"][key][
                                    "gpu_memory_mb"
                                ]
                            )
                        if len(times) >= 61:
                            break
                assert len(times) >= 61
                print(
                    f"Signed live stream: 60 frame intervals, {60 / (times[60] - times[0]):.2f} FPS, {max(reserved):.1f} MiB peak sampled PyTorch reservation.",
                    flush=True,
                )
                metrics = worker.get("/metrics").json()["cameras"][key]
                print(
                    "Recorded clip to authenticated PostgreSQL event and private JPEG passed.",
                    row["activity"],
                    metrics,
                    flush=True,
                )
                browser.post(f"/cameras/{key}/stop").raise_for_status()
        finally:
            for process in reversed(processes):
                process.terminate()
                process.wait(timeout=20)


if __name__ == "__main__":
    main()
