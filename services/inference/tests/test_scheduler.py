from secrets import token_urlsafe
from unittest.mock import Mock, patch
from uuid import uuid4

import pytest
from worker.cameras import Cameras
from worker.config import Settings
from worker.scheduler import frame_rate, next_camera
from worker.vision import Source


def test_round_robin_and_minimum() -> None:
    a, b, c = uuid4(), uuid4(), uuid4()
    assert next_camera([], set(), None) is None
    assert next_camera([a, b, c], {a, c}, a) == c
    assert next_camera([a, b, c], {a, b}, c) == a
    assert next_camera([a, b, c], {b}, None) == b
    assert [frame_rate(10, 2, n) for n in (1, 2, 4, 6)] == [10, 5, 2.5, 2]
    with pytest.raises(ValueError):
        frame_rate(10, 2, 0)


def test_waiting_promotes_fifo_and_stop_is_idempotent() -> None:
    config = Settings(
        api_service_token=token_urlsafe(32),
        inference_service_token=token_urlsafe(32),
        active_camera_cap=1,
    )
    cameras = Cameras(config, Mock(), Mock())
    a, b, c, org = [uuid4() for _ in range(4)]
    source = Source(source_type="webcam", source="0")
    with patch("worker.cameras.CameraWorker.run", return_value=None):
        assert cameras.start(a, org, source) == "starting"
        assert cameras.start(b, org, source) == "waiting"
        assert cameras.start(c, org, source) == "waiting"
        assert cameras.start(b, org, source) == "waiting"
        cameras.stop(a)
        assert cameras.active == {b}
        cameras.stop(a)
        cameras.stop(c)
        cameras.stop(b)
        assert cameras.snapshots() == []
