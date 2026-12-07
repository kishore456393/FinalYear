from dataclasses import replace
from uuid import uuid4

from worker.observations import Sighting, resolve, station_at


def test_propagation_expiry_conflicts_and_other_department() -> None:
    direct = Sighting(uuid4(), uuid4(), uuid4(), 1, "desk", "A", 0.9, 12)
    target = replace(direct, camera=uuid4(), employee=None, score=0)
    assert resolve(target, [target, direct], 10, {"A"}) == ("A", 0.9, False)
    assert resolve(target, [target, direct], 12, {"A"}) == (None, 0, False)
    assert resolve(target, [target, direct], 10, set()) == (None, 0, False)
    other = replace(direct, employee="B", camera=uuid4())
    assert resolve(direct, [direct, other], 10, {"A", "B"}) == ("A", 0.9, True)
    foreign = replace(direct, department=uuid4(), camera=uuid4())
    assert resolve(target, [target, direct, foreign], 10, {"A"}) == (None, 0, True)
    assert resolve(target, [target, replace(direct, org=uuid4())], 10, {"A"}) == (
        None,
        0,
        False,
    )


def test_rectangle_membership_and_ambiguity() -> None:
    r = {"station_id": "desk", "left": 0.1, "top": 0.1, "right": 0.5, "bottom": 0.5}
    assert station_at(None, [r], 0.3, 0.3) == "desk"
    assert station_at(None, [r], 0.9, 0.3) is None
    assert station_at(None, [r, {**r, "station_id": "other"}], 0.3, 0.3) is None
