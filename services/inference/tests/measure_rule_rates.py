"""Measure rule firing on one synthetic clip using real pose and phone inference."""

from pathlib import Path
from secrets import token_urlsafe
from tempfile import TemporaryDirectory

import cv2
from worker.config import Settings
from worker.rules import Rules
from worker.vision import Detector


def main() -> None:
    cfg = Settings(
        _env_file=None,
        inference_service_token=token_urlsafe(32),
        api_service_token=token_urlsafe(32),
    )
    detector = Detector(cfg)
    rules_config = {
        "motion_ratio": 0.045,
        "resting_seconds": 8,
        "inactivity_seconds": 10,
        "phone_seconds": 3,
        "interaction_seconds": 90,
        "phone_k": 4,
        "phone_m": 6,
        "phone_region_ratio": 0.12,
        "cooldown_seconds": 20,
        "interaction_distance": 1.1,
    }
    scene = cv2.imread(str(Path(__file__).parent / "fixtures/synthetic_phone_hold.png"))
    if scene is None:
        raise ValueError("Synthetic phone fixture unavailable")
    h, w = scene.shape[:2]
    scene = cv2.resize(scene, (960, round(960 * h / w)))
    with TemporaryDirectory() as folder:
        path = str(Path(folder) / "phone.avi")
        writer = cv2.VideoWriter(
            path, cv2.VideoWriter_fourcc(*"MJPG"), 10, (scene.shape[1], scene.shape[0])
        )
        assert writer.isOpened()
        for _ in range(160):
            writer.write(scene)
        writer.release()
        for fps in (10, 5, 2.5, 2):
            cap = cv2.VideoCapture(path)
            rules = Rules(cfg.pose_smoothing_seconds)
            detector.pose.predictor = None
            detector.next_phone_check = 0
            next_frame = 0.0
            fired = {}
            try:
                for index in range(160):
                    ok, frame = cap.read()
                    assert ok
                    timestamp = index / 10
                    if timestamp + 1e-8 < next_frame:
                        continue
                    next_frame += 1 / fps
                    tracks, phones = detector.detect(frame, timestamp)
                    for hit in rules.step(
                        timestamp, tracks, phones, rules_config, cfg.max_frame_gap
                    ):
                        fired.setdefault(hit.activity, timestamp)
            finally:
                cap.release()
            print(f"{fps:g} FPS: {fired}", flush=True)
            assert {"phone_use", "inactivity"} <= fired.keys()


if __name__ == "__main__":
    main()
