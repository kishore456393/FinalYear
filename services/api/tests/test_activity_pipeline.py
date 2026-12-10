"""Exercise the worker publisher against the real API and a disposable SQLite DB."""

import asyncio
import importlib.util
import json
import os
import socket
import subprocess
import sys
from collections import Counter
from collections.abc import Iterator
from pathlib import Path
from threading import Thread
from time import monotonic, sleep

import pytest
import uvicorn
from fastapi.testclient import TestClient
from sqlalchemy import select
from starlette.responses import Response
from starlette.types import Receive, Scope, Send

from app.models import ActivityEvent
from app.services.auth import ManagerIdentity

ROOT = Path(__file__).resolve().parents[3]
INFERENCE = ROOT / "services/inference"
Workspace = tuple[TestClient, ManagerIdentity, ManagerIdentity]


@pytest.fixture
def worker_api(workspace: Workspace) -> Iterator[str]:
    client, _, _ = workspace

    async def internal_only(scope: Scope, receive: Receive, send: Send) -> None:
        if scope["path"] in ("/internal/events", "/internal/embeddings"):
            await client.app(scope, receive, send)
        else:
            await Response(status_code=404)(scope, receive, send)

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        server = uvicorn.Server(
            uvicorn.Config(
                internal_only, lifespan="off", access_log=False, log_level="critical"
            )
        )
        thread = Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            deadline = monotonic() + 5
            while not server.started and thread.is_alive() and monotonic() < deadline:
                sleep(0.01)
            assert server.started
            yield f"http://127.0.0.1:{port}"
        finally:
            server.should_exit = True
            thread.join(5)


def run_case(
    workspace: Workspace, worker_api: str, case: str, tmp_path: Path, image: str = ""
) -> list[dict]:
    client, manager, _ = workspace
    interpreter = (
        INFERENCE
        / ".venv"
        / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    )
    if not interpreter.exists():
        if importlib.util.find_spec("cv2") is None:
            pytest.skip("Cross-service scenario requires the inference dependencies")
        interpreter = Path(sys.executable)
    windows = (
        {}
        if case in ("extended_interaction", "short_shift")
        else {"inactivity_seconds": 10, "resting_seconds": 8, "phone_seconds": 3}
    )
    assert client.patch("/settings", json=windows).status_code == 200
    camera = client.post(
        "/cameras", json={"name": "Fixture", "source_type": "webcam", "source": "0"}
    ).json()["id"]
    args = {
        "api": worker_api,
        "org": str(manager.org_id),
        "camera": camera,
        "case": case,
        "credential": client.app.state.config.api_service_token.get_secret_value(),
    }
    if image:
        args.update(image=image, directory=str(tmp_path))
    result = subprocess.run(
        [interpreter, INFERENCE / "tests/activity_scenario.py"],
        input=json.dumps(args),
        text=True,
        check=False,
        capture_output=True,
        timeout=150,
    )
    assert result.returncode == 0, "Isolated worker scenario failed"
    response = client.get("/events")
    assert response.status_code == 200
    rows = response.json()

    async def stored_ids() -> set[str]:
        async with client.app.state.database_sessions() as db:
            ids = await db.scalars(
                select(ActivityEvent.event_id).where(
                    ActivityEvent.org_id == manager.org_id
                )
            )
            return {str(key) for key in ids}

    assert asyncio.run(stored_ids()) == {row["event_id"] for row in rows}
    assert all(row["camera_id"] == camera and row["status"] == "new" for row in rows)
    if image:
        metrics = json.loads(result.stdout.strip().splitlines()[-1])
        print("Overlay", metrics)
        for row in rows:
            print(row["activity"], row["rule_fired_at"], row["status"], row["severity"])
        assert metrics["track_range"][0] == 0 and metrics["track_range"][1] >= 1
        assert metrics["motion_range"][0] < metrics["motion_range"][1]
        assert 0 < metrics["overlap"] <= metrics["checks"]
    return rows


@pytest.mark.parametrize(
    ("case", "expected"),
    [
        ("phone_use", {"phone_use": 1}),
        ("inactivity", {"inactivity": 1}),
        ("resting", {"resting": 1}),
        ("bench_resting", {"resting": 1, "inactivity": 1}),
        ("short_shift", {}),
        ("extended_interaction", {"extended_interaction": 1, "inactivity": 2}),
        ("negative", {}),
        ("brief_phone", {}),
        ("far", {"inactivity": 2}),
    ],
)
def test_scripted_activity_pipeline(
    workspace: Workspace, worker_api: str, tmp_path: Path, case: str, expected: dict
) -> None:
    rows = run_case(workspace, worker_api, case, tmp_path)
    assert Counter(r["activity"] for r in rows) == expected
    for row in rows:
        assert row["severity"] == (
            "needs_review" if row["activity"] == "extended_interaction" else "alert"
        )


@pytest.mark.skipif(
    os.environ.get("RUN_SYNTHETIC_VIDEO") != "1",
    reason="Opt-in synthetic video model replay",
)
def test_synthetic_video_pipeline(
    workspace: Workspace, worker_api: str, tmp_path: Path
) -> None:
    rows = run_case(
        workspace,
        worker_api,
        "live",
        tmp_path,
        str(INFERENCE / "tests/fixtures/synthetic_phone_hold.png"),
    )
    assert Counter(r["activity"] for r in rows) == {"phone_use": 1, "inactivity": 1}
