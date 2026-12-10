"""Drive an isolated API fixture using real worker sessions and the event publisher."""

import json
import sys
from pathlib import Path
from time import monotonic, sleep
from uuid import UUID

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from worker.cameras import CameraWorker
from worker.config import Settings
from worker.events import Publisher, Session
from worker.vision import Faces, Source, Track, jpeg


def subject(key: int, x: int, down: bool) -> Track:
    points = [(x + 10.0, 30.0)] * 17
    points[0] = (x + 10.0, 40.0 if down else 10.0)
    points[11] = points[12] = (x + 10.0, 65.0)
    return Track(key, (x, 0, x + 30, 80), points, 0.95)


def scripted(case: str, session: Session, publisher: Publisher, camera: UUID) -> None:
    seconds = {
        "phone_use": 5,
        "inactivity": 12,
        "resting": 10,
        "bench_resting": 15,
        "short_shift": 15,
        "extended_interaction": 95,
        "negative": 95,
        "far": 95,
        "brief_phone": 5,
    }[case]
    frame = np.zeros((180, 640, 3), dtype=np.uint8)
    bench_pose = case in ("bench_resting", "short_shift")
    fps = 2 if bench_pose else 10
    for tick in range(seconds * fps):
        x = 20 + (tick % 10) * 10 if case == "negative" else 20
        tracks = [subject(1, x, case == "resting")]
        if bench_pose:
            jitter = 6 if tick % 2 else 0
            track = tracks[0]
            track.box = (10, 10, 170, 46)
            track.points = [
                (100 - p[1], p[0] - 10 + jitter) if p is not None else None
                for p in track.points
            ]
        if case in ("extended_interaction", "negative", "far"):
            tracks.append(
                subject(2, x + (240 if case in ("negative", "far") else 64), False)
            )
        holding = case == "phone_use" or (
            case in ("negative", "brief_phone") and tick < 10
        )
        phones = [[x + 7, 28, x + 14, 36]] if holding else []
        _, hits = session.analyze(
            tick / fps, frame, tracks, phones if tick % 3 == 0 else None
        )
        for hit in hits:
            publisher.offer(session.event(camera, hit), jpeg(frame))
    assert session.thresholds, "Worker did not receive the organization settings"


def replay(
    image: str,
    directory: Path,
    config: Settings,
    org: UUID,
    camera: UUID,
    publisher: Publisher,
) -> None:
    scene = cv2.imread(image)
    if scene is None:
        raise ValueError("Synthetic source frame unavailable.")
    h, w = scene.shape[:2]
    scene = cv2.resize(scene, (960, round(960 * h / w)))
    h, w = scene.shape[:2]
    path = directory / "synthetic.avi"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 10, (w, h))
    assert writer.isOpened()
    for tick in range(160):
        # Empty room, then a moving phone holder, then a stationary hold.
        displacement = max(0, 30 - tick) * 3
        view = cv2.warpAffine(
            scene, np.float32([[1, 0, displacement], [0, 1, 0]]), (w, h)
        )
        writer.write(np.zeros_like(scene) if tick < 10 else view)
    writer.release()
    worker = CameraWorker(
        camera,
        org,
        Source(source_type="file", source=str(path)),
        config,
        Faces(config),
        publisher,
    )
    worker.thread.start()
    samples = []
    seq = 0
    deadline = monotonic() + 100
    try:
        while seq < 159 and monotonic() < deadline:
            seq, frame = worker.next_frame(seq)
            if frame:
                samples.append((seq, worker.metrics.tracks, dict(worker.metrics.rules)))
        assert seq >= 159, "Replay did not complete"
    finally:
        worker.stop.set()
        worker.thread.join(10)
    motion = [
        v["motion"]
        for _, _, rules in samples
        for v in rules.values()
        if v["motion"] is not None
    ]
    overlap = [
        v["phone_overlap"]
        for _, _, rules in samples
        for v in rules.values()
        if v["phone_overlap"] is not None
    ]
    print(
        json.dumps(
            {
                "observations": len(samples),
                "track_range": [min(s[1] for s in samples), max(s[1] for s in samples)],
                "motion_range": [min(motion), max(motion)] if motion else [],
                "overlap": sum(overlap),
                "checks": len(overlap),
            }
        ),
        flush=True,
    )


def main() -> None:
    args = json.loads(input())
    config = Settings(
        _env_file=None,
        api_url=args["api"],
        api_service_token=args["credential"],
        inference_service_token=args["credential"],
    )
    org, camera = UUID(args["org"]), UUID(args["camera"])
    publisher = Publisher(config)
    publisher.thread.start()
    try:
        if "image" in args:
            replay(
                args["image"], Path(args["directory"]), config, org, camera, publisher
            )
        else:
            scripted(
                args["case"], Session(config, org, Faces(config)), publisher, camera
            )
        # Once the queue drains, allow the in-flight HTTP request to finish before shutdown.
        deadline = monotonic() + 10
        while not publisher.queue.empty() and monotonic() < deadline:
            sleep(0.01)
        assert publisher.queue.empty()
    finally:
        publisher.stop.set()
        publisher.thread.join(10)
    assert not publisher.thread.is_alive() and publisher.dropped == 0


if __name__ == "__main__":
    main()
