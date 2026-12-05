"""Clarity estimates use visible evidence in the triggering frame; all inputs are fractions."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Proof:
    face_size: float = 0
    face_sharpness: float = 0
    phone_size: float = 0
    phone_overlap: float = 0
    hands: float = 0
    keypoints: float = 0
    body_size: float = 0
    unobstructed: float = 0
    second_person: float = 0


def clarity(activity: str, proof: Proof) -> float:
    """Weight the cues that distinguish each activity. Missing evidence contributes zero."""
    if activity == "identity":
        score = (proof.face_size + proof.face_sharpness) / 2
    elif activity == "phone_use":
        score = 0.35 * proof.phone_size + 0.45 * proof.phone_overlap + 0.2 * proof.hands
    elif activity in ("inactivity", "resting"):
        score = 0.5 * proof.keypoints + 0.25 * (proof.body_size + proof.unobstructed)
    elif activity == "extended_interaction":
        score = min(proof.keypoints, proof.second_person)
    else:
        raise ValueError("Unknown proof type")
    return min(1.0, max(0.0, score))


def intersection(subject: tuple[int, int, int, int], box: tuple | list) -> float:
    x, y, r, b = subject
    left, top, right, bottom = box
    return max(0, min(r, right) - max(x, left)) * max(0, min(b, bottom) - max(y, top))
