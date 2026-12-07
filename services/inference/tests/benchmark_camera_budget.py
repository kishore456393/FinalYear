"""Benchmark simultaneous file cameras using the installed demo weights and a temporary scene."""

import argparse
import json
import subprocess
from pathlib import Path
from secrets import token_urlsafe
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from unittest.mock import patch
from uuid import uuid4

import cv2
import numpy as np
import torch
from worker.cameras import Cameras
from worker.config import Settings
from worker.events import Publisher
from worker.vision import Faces, Source


def device_memory() -> int:
    result = subprocess.run(
        [
            "nvidia-smi",
            "--id=0",
            "--query-gpu=memory.used",
            "--format=csv,noheader,nounits",
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=5,
    )
    return int(result.stdout.strip())


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--synthetic-person",
        action="store_true",
        help="Use the repository synthetic phone-hold scene.",
    )
    args = parser.parse_args()
    config = Settings(
        _env_file=None,
        api_service_token=token_urlsafe(32),
        inference_service_token=token_urlsafe(32),
        device="cuda:0",
    )
    org = uuid4()
    cameras = Cameras(config, Faces(config), Publisher(config))
    frame = np.full((640, 480, 3), 185, dtype=np.uint8)
    for x in (80, 180, 280, 380):
        cv2.circle(frame, (x, 160), 25, (70, 80, 95), -1)
        cv2.rectangle(frame, (x - 24, 188), (x + 24, 312), (110, 70, 50), -1)
        for offset in (-14, 14):
            cv2.line(frame, (x + offset, 310), (x + offset * 2, 415), (60, 60, 65), 14)
    if args.synthetic_person:
        scene = cv2.imread(
            str(Path(__file__).parent / "fixtures/synthetic_phone_hold.png")
        )
        if scene is None:
            raise ValueError("Missing synthetic person fixture")
        h, w = scene.shape[:2]
        frame = cv2.resize(scene, (960, round(960 * h / w)))
    baseline = device_memory()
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
                        str(video),
                        cv2.VideoWriter_fourcc(*"MJPG"),
                        10,
                        (frame.shape[1], frame.shape[0]),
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
                samples = []
                while monotonic() - start < 12:
                    samples.append(device_memory())
                    sleep(0.25)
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
                            "gpu_baseline_mib": baseline,
                            "device_peak_mib": max(samples),
                            "tracks": [w.metrics.tracks for w in workers],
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
