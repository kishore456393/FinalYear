"""Replay the same colour-coded synthetic clip at each scheduler allocation."""

from pathlib import Path

import cv2
import numpy as np
import pytest
from test_rules import CONFIG, person
from worker.rules import Rules


@pytest.mark.parametrize("fps", [10, 5, 2.5, 2])
def test_low_rate_clip(tmp_path: Path, fps: float) -> None:
    path = tmp_path / "station.avi"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 10, (96, 96))
    assert writer.isOpened()
    frame = np.zeros((96, 96, 3), np.uint8)
    cv2.rectangle(frame, (10, 5), (40, 80), (0, 200, 0), -1)
    cv2.rectangle(frame, (17, 26), (24, 34), (0, 0, 255), -1)
    for _ in range(130):
        writer.write(frame)
    writer.release()
    reader = cv2.VideoCapture(str(path))
    rules = Rules()
    config = {
        **CONFIG,
        "phone_seconds": 3,
        "phone_k": 4,
        "phone_m": 6,
        "inactivity_seconds": 10,
    }
    fired = {}
    next_sample = next_phone = 0.0
    try:
        for index in range(130):
            ok, image = reader.read()
            assert ok
            now = index / 10
            if now + 1e-8 < next_sample:
                continue
            next_sample += 1 / fps
            body = cv2.inRange(image, (0, 100, 0), (100, 255, 100))
            x, _, _, _ = cv2.boundingRect(body)
            phones = None
            if now + 1e-8 >= next_phone:
                px, py, w, h = cv2.boundingRect(
                    cv2.inRange(image, (0, 0, 140), (100, 100, 255))
                )
                phones = [[px, py, px + w, py + h]] if w else []
                next_phone = (int((now + 1e-8) / 0.3) + 1) * 0.3
            for hit in rules.step(now, [person(1, x, False)], phones, config, 3):
                fired.setdefault(hit.activity, now)
    finally:
        reader.release()
    assert {"phone_use", "inactivity"} <= fired.keys()
    print(
        f"{fps:g} FPS: phone {fired['phone_use']}s, inactivity {fired['inactivity']}s"
    )
