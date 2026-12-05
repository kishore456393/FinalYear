from dataclasses import dataclass

import numpy as np


def match(
    vector: list[float], templates: list[dict], threshold: float, margin: float
) -> tuple[str | None, float]:
    sample = np.asarray(vector, dtype=np.float32)
    sample_norm = np.linalg.norm(sample)
    scores: dict[str, float] = {}
    for item in templates:
        template = np.asarray(item["embedding"], dtype=np.float32)
        norm = np.linalg.norm(template) * sample_norm
        if not norm:
            continue
        score = float(np.clip(np.dot(template, sample) / norm, -1, 1))
        key = item["employee_id"]
        scores[key] = max(scores.get(key, -1), score)
    ranked = sorted(scores.items(), key=lambda p: p[1], reverse=True)
    if not ranked:
        return None, 0
    key, score = ranked[0]
    if score < threshold or (len(ranked) > 1 and score - ranked[1][1] < margin):
        return None, score
    return key, score


@dataclass
class Identity:
    employee: str | None = None
    candidate: str | None = None
    votes: int = 0
    score: float = 0
    best_score: float | None = None
    candidate_score: float = 0
    next_sample: float = 0
    last_seen: float = 0
    last_confirmed: float = 0

    def observe(self, key: str | None, score: float, required: int) -> None:
        self.best_score = max(
            score, self.best_score if self.best_score is not None else score
        )
        if self.employee and key and self.employee != key:
            self.employee = None
            self.candidate = None
            self.votes = 0
            self.score = 0
            return
        if self.employee:
            return
        self.votes = (
            self.votes + 1 if key and self.candidate == key else int(key is not None)
        )
        self.candidate_score = (
            max(self.candidate_score, score) if key and self.candidate == key else score
        )
        self.candidate = key
        if key and self.votes >= required:
            self.employee = key
            self.score = self.candidate_score


class TrackIdentities:
    def __init__(self) -> None:
        self.tracks: dict[int, Identity] = {}

    def retain(
        self, keys: set[int], eligible: set[str], *, now: float, max_gap: float
    ) -> None:
        self.tracks = {
            k: v
            for k, v in self.tracks.items()
            if now - v.last_seen <= max_gap
            and (not v.employee or v.employee in eligible)
            and (not v.candidate or v.candidate in eligible)
        }
        for key in self.tracks.keys() & keys:
            self.tracks[key].last_seen = now
