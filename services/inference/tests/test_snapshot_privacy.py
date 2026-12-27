from secrets import token_urlsafe
from unittest.mock import Mock
from uuid import uuid4

import cv2
import numpy as np
import pytest
from worker import cameras
from worker.config import Settings
from worker.events import Session
from worker.identity import Identity
from worker.observations import Observations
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
    session.quality = ["small", "usable", "small"]
    session.templates = []
    session.ids.tracks = {}
    session.rules.diagnostics = {}
    session.analyze.return_value = ({1: "EMP-04 - Sample Volunteer"}, [Mock()])
    monkeypatch.setattr(cameras, "Session", lambda *_: session)
    publisher = Mock()
    config = Settings(
        inference_service_token=token_urlsafe(32), api_service_token=token_urlsafe(32)
    )
    worker = cameras.CameraWorker(uuid4(), uuid4(), Mock(), config, Mock(), publisher)
    publisher.offer.side_effect = lambda *_: worker.stop.set()
    worker.process(Mock(read=lambda: (True, frame)))
    assert worker.metrics.face_quality == {"small": 2, "usable": 1}
    snapshot = publisher.offer.call_args.args[1]
    assert snapshot == jpeg(annotate(frame, [track], None))
    assert snapshot != worker.latest
    for encoded in (snapshot, worker.latest):
        decoded = cv2.imdecode(np.frombuffer(encoded, dtype=np.uint8), cv2.IMREAD_COLOR)
        assert decoded[80, 280, 0] < 10
        assert decoded[80, 284, 0] > 245


def test_cameras_render_same_registered_label_for_a_shared_station(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = Settings(
        inference_service_token=token_urlsafe(32), api_service_token=token_urlsafe(32)
    )
    org, department, station = uuid4(), uuid4(), uuid4()
    observations = Observations()
    frame = np.zeros((100, 320, 3), dtype=np.uint8)
    draw_label = Mock(wraps=cv2.putText)
    monkeypatch.setattr(cv2, "putText", draw_label)
    monkeypatch.setattr(cameras, "monotonic", lambda: 10.0)

    def render(track_id: int, same_station: bool, confirmed: bool) -> str:
        source = Mock(
            source_type="webcam",
            department_id=department,
            station_id=station if same_station else uuid4(),
            regions=[],
        )
        worker = cameras.CameraWorker(uuid4(), org, source, config, Mock(), Mock())
        worker.observations = observations
        track = Track(track_id, (2, 30, 50, 95), [], 0.9)
        detector = Mock(device="cpu")
        detector.detect.return_value = ([track], None)
        monkeypatch.setattr(cameras, "Detector", lambda _: detector)
        session = Session(config, org, Mock(), department)
        session.templates = [
            {"employee_id": "employee", "code": "EMP-04", "name": "Sample Volunteer"}
        ]
        session.ids.tracks[track_id] = Identity(
            employee="employee" if confirmed else None,
            last_confirmed=10.0,
            score=0.9 if confirmed else 0.0,
        )
        session.analyze = Mock(return_value=({}, []))
        monkeypatch.setattr(cameras, "Session", lambda *_: session)

        def read() -> tuple[bool, np.ndarray]:
            worker.stop.set()
            return True, frame

        worker.process(Mock(read=read))
        return draw_label.call_args.args[1]

    assert render(1, same_station=True, confirmed=True) == "EMP-04 - Sample Volunteer"
    assert render(7, same_station=True, confirmed=False) == "EMP-04 - Sample Volunteer"
    assert render(1, same_station=False, confirmed=False) == "#1 Unidentified"
