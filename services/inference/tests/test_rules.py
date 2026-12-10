import pytest
from worker.identity import Identity, TrackIdentities, match
from worker.rules import Rules, close, phone_near, resting
from worker.vision import Track

CONFIG = {
    "motion_ratio": 0.04,
    "phone_region_ratio": 0.1,
    "phone_k": 2,
    "phone_m": 3,
    "inactivity_seconds": 2,
    "resting_seconds": 2,
    "interaction_seconds": 2,
    "phone_seconds": 2,
    "interaction_distance": 1.1,
    "cooldown_seconds": 3,
}


def person(key: int, x: int, head_down: bool = True) -> Track:
    points = [(x + 10.0, 30.0)] * 17
    points[0] = (x + 10.0, 42.0 if head_down else 5.0)
    points[11] = points[12] = (x + 10.0, 60.0)
    return Track(key, (x, 0, x + 30, 80), points, 0.9)


def test_persistent_behavior_fires_once_and_missing_frames_reset() -> None:
    a, b = person(1, 10), person(2, 65)
    rules = Rules()
    hits = [
        h.activity
        for t in range(10)
        for h in rules.step(t, [a, b], [[18, 28, 22, 35]], CONFIG, 1.5)
    ]
    assert sorted(hits) == sorted(
        ["inactivity"] * 2 + ["resting"] * 2 + ["extended_interaction", "phone_use"]
    )
    assert rules.diagnostics[1] == {
        "motion": 0.0,
        "motion_limit": 0.04,
        "phone_overlap": True,
        "distance": 0.6875,
        "resting_pose": True,
        "inactivity_elapsed": 2,
        "inactivity_target": 2,
        "inactivity_fired": True,
        "resting_elapsed": 2,
        "resting_target": 2,
        "resting_fired": True,
    }
    assert not rules.step(20, [a, b], [], CONFIG, 1.5)
    assert not rules.step(21, [], [], CONFIG, 1.5)
    assert not rules.step(22, [a, b], [], CONFIG, 1.5)


def test_crossing_moving_upright_and_distant_phones() -> None:
    rules = Rules()
    for t in range(7):
        a = person(1, t * 15, False)
        b = person(2, 250 - t * 15, False)
        assert not rules.step(t, [a, b], [[500, 500, 510, 510]], CONFIG, 2)
    assert not resting(a)
    assert not phone_near(a, [], 0.1)
    assert not close(person(1, 0), person(2, 300), 1.0)
    no_pose = Track(1, (0, 0, 20, 30), [None] * 17, 0.8)
    assert not any(rules.step(t, [no_pose], [], CONFIG, 2) for t in range(10, 15))


@pytest.mark.parametrize("fps", [2, 5, 10])
def test_resting_and_inactivity_tolerate_brief_keypoint_jitter(fps: int) -> None:
    rules = Rules()
    config = {**CONFIG, "motion_ratio": 0.045}
    baseline = person(1, 40)
    hits = []
    for frame in range(4 * fps):
        track = person(1, 40 + (4 if frame % 2 else 0))
        track.box = baseline.box
        hits.extend(rules.step(frame / fps, [track], None, config, 3))
    assert [hit.activity for hit in hits] == ["inactivity", "resting"]


@pytest.mark.parametrize("fps", [2, 5, 10])
def test_sustained_movement_and_missing_pose_prevent_stillness_alerts(fps: int) -> None:
    rules = Rules()
    for frame in range(4 * fps):
        track = person(1, round(40 + 20 * frame / fps))
        assert not rules.step(frame / fps, [track], None, CONFIG, 3)

    track.points = [None] * 17
    assert not rules.step(4, [track], None, CONFIG, 3)
    assert rules.diagnostics[1]["motion"] is None


@pytest.mark.parametrize("fps", [2, 5])
def test_lying_down_with_small_pose_shifts_alerts_in_demo(fps: int) -> None:
    config = {
        **CONFIG,
        "motion_ratio": 0.045,
        "inactivity_seconds": 10,
        "resting_seconds": 8,
    }
    baseline = person(1, 40)
    rules = Rules()
    fired = {}
    for frame in range(15 * fps):
        now = frame / fps
        jitter = 6 if frame % 2 else 0
        track = Track(
            1,
            (10, 20, 170, 56),
            [
                (100 - point[1], point[0] - 20 + jitter) if point else None
                for point in baseline.points
            ],
            0.9,
        )
        for hit in rules.step(now, [track], None, config, 3):
            fired[hit.activity] = now
    assert fired == {"resting": 8, "inactivity": 10}


def test_identity_vote_conflict_loss_revocation_and_ambiguity() -> None:
    cache = TrackIdentities()
    state = cache.tracks.setdefault(1, Identity())
    for _ in range(2):
        state.observe("a", 0.8, 3)
    assert state.employee is None
    state.observe("a", 0.7, 3)
    assert state.employee == "a"
    assert state.score == 0.8
    assert state.best_score == 0.8
    state.observe("b", 0.9, 3)
    assert state.employee is None
    for _ in range(3):
        state.observe("b", 0.9, 3)
    cache.retain({1}, {"a"}, now=0, max_gap=3)
    assert not cache.tracks
    cache.tracks[1] = Identity(employee="a")
    cache.retain(set(), {"a"}, now=3.01, max_gap=3)
    assert not cache.tracks
    templates = [
        {"employee_id": "a", "embedding": [1, 0]},
        {"employee_id": "b", "embedding": [0.999, 0.001]},
    ]
    assert match([1, 0], templates, 0.45, 0.04)[0] is None
    assert match([0, 1], templates, 0.45, 0.04)[0] is None
    assert match([1, 0], templates[:1], 0.45, 0.04)[0] == "a"


def test_phone_window_uses_elapsed_time_at_different_rates() -> None:
    a = person(1, 10)
    for fps in (5, 10, 20):
        rules = Rules()
        fired = [
            tick / fps
            for tick in range(6 * fps)
            for hit in rules.step(tick / fps, [a], [[18, 28, 22, 35]], CONFIG, 2)
            if hit.activity == "phone_use"
        ]
        assert len(fired) == 1
        assert 2.9 - 1e-8 <= fired[0] <= 2.9 + 1 / fps


def test_track_gap_at_limit_and_after_expiry(caplog) -> None:
    import logging

    a, b = person(1, 10), person(2, 65)
    for gap in (3.0, 3.01):
        rules = Rules()
        for t in (0, 0.5, 1):
            rules.step(t, [a, b], [[18, 28, 22, 35]], CONFIG, 3)
        rules.step(2, [], None, CONFIG, 3)
        with caplog.at_level(logging.INFO):
            hits = rules.step(1 + gap, [a, b], [[18, 28, 22, 35]], CONFIG, 3)
        if gap == 3:
            assert {hit.activity for hit in hits} == {
                "inactivity",
                "resting",
                "extended_interaction",
                "phone_use",
            }
        else:
            assert not hits
            assert "track_gap_expired" in caplog.text


def test_phone_crop_uses_class_threshold_and_translates_boxes() -> None:
    from types import SimpleNamespace
    from unittest.mock import Mock

    import numpy as np
    from worker.vision import Detector

    detector = Detector.__new__(Detector)
    detector.config = SimpleNamespace(
        phone_crop_padding=0.2,
        phone_upper_fraction=0.7,
        phone_image_size=960,
        phone_confidence=0.12,
    )
    detector.device = "cpu"
    detector.phone = Mock(
        return_value=[
            SimpleNamespace(boxes=SimpleNamespace(xyxy=np.array([[2, 4, 10, 12]])))
        ]
    )
    track = person(1, 50)
    boxes = detector.phone_boxes(np.zeros((100, 100, 3), dtype=np.uint8), [track])
    assert boxes == [[46, 4, 54, 12]]
    args, kwargs = detector.phone.call_args
    assert args[0].shape == (72, 42, 3)
    assert (
        kwargs["classes"] == [67] and kwargs["conf"] == 0.12 and kwargs["imgsz"] == 960
    )
