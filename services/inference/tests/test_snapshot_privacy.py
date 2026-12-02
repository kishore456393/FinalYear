from secrets import token_urlsafe
from unittest.mock import Mock
from uuid import uuid4

import numpy as np
import pytest
from worker import cameras
from worker.config import Settings
from worker.vision import Track, annotate, jpeg


def test_event_snapshot_omits_live_identity_overlay(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    frame = np.zeros((100, 320, 3), dtype=np.uint8)
    track = Track(1, (2, 30, 50, 95), [], 0.9)
    detector = Mock(device="cpu")
    detector.detect.return_value = ([track], [])
    monkeypatch.setattr(cameras, "Detector", lambda _: detector)
    session = Mock()
    session.ids.tracks = {}
    session.rules.diagnostics = {}
    session.analyze.return_value = ({1: "Sample Volunteer"}, [Mock()])
    monkeypatch.setattr(cameras, "Session", lambda *_: session)
    publisher = Mock()
    config = Settings(
        inference_service_token=token_urlsafe(32), api_service_token=token_urlsafe(32)
    )
    worker = cameras.CameraWorker(uuid4(), uuid4(), Mock(), config, Mock(), publisher)
    publisher.offer.side_effect = lambda *_: worker.stop.set()
    worker.process(Mock(read=lambda: (True, frame)))
    assert publisher.offer.call_args.args[1] == jpeg(annotate(frame, [track], None))
    assert publisher.offer.call_args.args[1] != worker.latest
