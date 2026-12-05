"""Benchmark simultaneous file cameras using the installed demo weights and a temporary scene."""

import json
from pathlib import Path
from secrets import token_urlsafe
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from unittest.mock import patch
from uuid import uuid4

import cv2
import torch
import ultralytics
from worker.cameras import Cameras
from worker.config import Settings
from worker.events import Publisher
from worker.vision import Faces, Source


def main() -> None:
    config = Settings(
        _env_file=None,
        api_service_token=token_urlsafe(32),
        inference_service_token=token_urlsafe(32),
        device="cuda:0",
    )
    org = uuid4()
    cameras = Cameras(config, Faces(config), Publisher(config))
    frame = cv2.imread(str(Path(ultralytics.__file__).parent / "assets" / "bus.jpg"))
    frame = cv2.resize(frame, (480, 640))
    with (
        TemporaryDirectory() as temp,
        patch(
            "worker.events.fetch_feed", return_value={"templates": [], "thresholds": {}}
        ),
    ):
        keys = []
        try:
            for target in (1, 2, 4, 6):
                while len(keys) < target:
                    key = uuid4()
                    video = Path(temp) / f"{key}.avi"
                    writer = cv2.VideoWriter(
                        str(video), cv2.VideoWriter_fourcc(*"MJPG"), 10, (480, 640)
                    )
                    for _ in range(60):
                        writer.write(frame)
                    writer.release()
                    cameras.start(
                        key, org, Source(source_type="file", source=str(video))
                    )
                    keys.append(key)
                deadline = monotonic() + 90
                workers = cameras.snapshots()
                while min(w.metrics.frames for w in workers) < 4:
                    if monotonic() > deadline:
                        raise RuntimeError("Camera failed to deliver annotated frames")
                    sleep(0.1)
                start = monotonic()
                initial = [w.metrics.frames for w in workers]
                torch.cuda.reset_peak_memory_stats()
                sleep(12)
                elapsed = monotonic() - start
                rates = [
                    round((w.metrics.frames - n) / elapsed, 2)
                    for w, n in zip(workers, initial, strict=True)
                ]
                if min(rates) <= 0 or any(w.latest is None for w in workers):
                    raise RuntimeError("Camera lost coverage during measurement")
                print(
                    json.dumps(
                        {
                            "cameras": target,
                            "fps": rates,
                            "total_fps": round(sum(rates), 2),
                            "peak_reserved_mib": round(
                                torch.cuda.max_memory_reserved() / 1048576, 1
                            ),
                        }
                    ),
                    flush=True,
                )
        finally:
            for key in reversed(keys):
                cameras.stop(key)


if __name__ == "__main__":
    main()
