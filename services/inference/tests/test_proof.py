import pytest
from worker.proof import Proof, clarity


@pytest.mark.parametrize(
    ("activity", "cues"),
    [
        ("identity", {"face_size": 1, "face_sharpness": 1}),
        ("phone_use", {"phone_size": 1, "phone_overlap": 1, "hands": 1}),
        ("inactivity", {"body_size": 1, "keypoints": 1, "unobstructed": 1}),
        ("resting", {"body_size": 1, "keypoints": 1, "unobstructed": 1}),
        ("extended_interaction", {"keypoints": 1, "second_person": 1}),
    ],
)
def test_proof_depends_on_visible_evidence(
    activity: str, cues: dict[str, float]
) -> None:
    assert clarity(activity, Proof()) == 0
    assert clarity(activity, Proof(**cues)) == 1
    for cue in cues:
        assert clarity(activity, Proof(**{**cues, cue: 0})) < 1


def test_interaction_requires_both_people() -> None:
    assert clarity("extended_interaction", Proof(keypoints=1)) == 0
    with pytest.raises(ValueError):
        clarity("unknown", Proof())
