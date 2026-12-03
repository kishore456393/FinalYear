from secrets import token_urlsafe
from unittest.mock import Mock
from uuid import uuid4

import cv2
import numpy as np
import pytest
from worker import cameras
from worker.config import Settings
from worker.vision import Track, annotate, jpeg


def test_event_snapshot_omits_live_identity_overlay(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    frame = np.broadcast_to(
        ((np.arange(320) // 4 % 2) * 255).astype(np.uint8)[None, :, None],
        (100, 320, 3),
    ).copy()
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
    snapshot = publisher.offer.call_args.args[1]
    assert snapshot == jpeg(annotate(frame, [track], None))
    assert snapshot != worker.latest
    for encoded in (snapshot, worker.latest):
        decoded = cv2.imdecode(np.frombuffer(encoded, dtype=np.uint8), cv2.IMREAD_COLOR)
        assert decoded[80, 280, 0] < 10
        assert decoded[80, 284, 0] > 245
