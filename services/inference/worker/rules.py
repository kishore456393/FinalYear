"""Temporal rule evidence, scoped to one stream session."""

import logging
from collections import deque
from dataclasses import dataclass, replace
from itertools import combinations
from math import dist, expm1, hypot
from statistics import median

from .config import DEFAULT_POSE_SMOOTHING_SECONDS
from .vision import Track


def motion_ratio(first: Track, second: Track) -> float:
    left, top, right, bottom = first.box
    body_size = max(1, right - left, bottom - top)
    pairs = [
        dist(a, b) / body_size
        for a, b in zip(first.points[5:], second.points[5:])
        if a and b
    ]
    return median(pairs) if len(pairs) >= 3 else float("inf")


def _smooth_pose(previous: Track, current: Track, weight: float) -> Track:
    points = [
        point
        if before is None or point is None
        else (
            before[0] + (point[0] - before[0]) * weight,
            before[1] + (point[1] - before[1]) * weight,
        )
        for before, point in zip(previous.points, current.points, strict=True)
    ]
    return replace(current, points=points)


def resting(track: Track) -> bool:
    nose = track.points[0]
    shoulders = [p for p in track.points[5:7] if p]
    hips = [p for p in track.points[11:13] if p]
    if not shoulders:
        return False
    sx, sy = (sum(v) / len(v) for v in zip(*shoulders))
    if nose and nose[1] > sy:
        return True
    if not hips:
        return False
    hx, hy = (sum(v) / len(v) for v in zip(*hips))
    return abs(hx - sx) > abs(hy - sy) and hypot(hx - sx, hy - sy) > 0


def phone_near(track: Track, phones: list[list[float]], radius: float) -> bool:
    margin = radius * max(1, track.box[3] - track.box[1])
    return any(
        x - margin <= p[0] <= right + margin and y - margin <= p[1] <= bottom + margin
        for x, y, right, bottom in phones
        for p in [track.points[i] for i in (0, 9, 10)]
        if p
    )


def close(a: Track, b: Track, threshold: float) -> bool:
    return distance_ratio(a, b) <= threshold


def distance_ratio(a: Track, b: Track) -> float:
    def center(t: Track) -> tuple[float, float]:
        x, y, r, b = t.box
        return (x + r) / 2, (y + b) / 2

    scale = max(1, (a.box[3] - a.box[1] + b.box[3] - b.box[1]) / 2)
    return dist(center(a), center(b)) / scale


@dataclass
class Window:
    since: float | None = None
    fired: bool = False
    next_allowed: float = 0


def advance(
    state: Window, now: float, positive: bool, seconds: float, cooldown: float
) -> tuple[Window, float | None]:
    if not positive:
        return Window(next_allowed=state.next_allowed), None
    since = now if state.since is None else state.since

    trigger = not state.fired and now - since >= seconds and now >= state.next_allowed
    return Window(
        since,
        state.fired or trigger,
        now + cooldown if trigger else state.next_allowed,
    ), since if trigger else None


@dataclass
class Trigger:
    activity: str
    track: Track
    duration: float
    partner_id: int | None = None
    clarity_score: float = 0


# Existing settings store the window and required support in units of 0.3 seconds.
PHONE_TIME_UNIT = 0.3


def supported(
    history: deque[tuple[float, bool]],
    now: float,
    positive: bool,
    required: float,
    window: float,
) -> bool:
    start = now - window
    history.append((now, positive))
    while len(history) > 1 and history[1][0] <= start:
        history.popleft()
    if history[0][0] > start + 1e-8:
        return False
    duration = 0.0
    previous = now
    for timestamp, nearby in reversed(history):
        if nearby:
            duration += previous - max(start, timestamp)
        previous = timestamp
    return duration + 1e-8 >= required


class Rules:
    def __init__(
        self, pose_smoothing_seconds: float = DEFAULT_POSE_SMOOTHING_SECONDS
    ) -> None:
        self.pose_smoothing_seconds = pose_smoothing_seconds
        self.smoothed_poses: dict[int, Track] = {}
        self.anchors: dict[int, Track] = {}
        self.votes: dict[int, deque[tuple[float, bool]]] = {}
        self.windows: dict[tuple[str, tuple[int, ...]], Window] = {}
        self.last_seen: dict[int, float] = {}
        self.last: float | None = None
        self.diagnostics: dict[int, dict[str, float | bool | None]] = {}

    def step(
        self,
        now: float,
        tracks: list[Track],
        phones: list[list[float]] | None,
        config: dict,
        max_gap: float,
    ) -> list[Trigger]:
        rewind = self.last is not None and now < self.last
        self.last = now
        expired = {
            key
            for key, seen in self.last_seen.items()
            if rewind or now - seen > max_gap
        }
        if expired:
            reason = "timestamp_rewind" if rewind else "track_gap_expired"
            for key in expired:
                logging.getLogger(__name__).info(
                    "activity_timer_reset reason=%s track=%d", reason, key
                )
                del self.last_seen[key]
                self.smoothed_poses.pop(key, None)
                self.anchors.pop(key, None)
                self.votes.pop(key, None)
            self.windows = {
                k: w for k, w in self.windows.items() if expired.isdisjoint(k[1])
            }
        hits = []
        still = {}
        self.diagnostics = {}

        def update(
            activity: str,
            ids: tuple[int, ...],
            track: Track,
            condition: bool,
            window: str,
        ) -> None:
            key = (activity, ids)
            self.windows[key], start = advance(
                self.windows.get(key, Window()),
                now,
                condition,
                config[window],
                config["cooldown_seconds"],
            )
            if start is not None:
                hits.append(
                    Trigger(
                        activity, track, now - start, ids[1] if len(ids) > 1 else None
                    )
                )

        for track in tracks:
            key = track.key
            pose = track
            previous_pose = self.smoothed_poses.get(key)
            if self.pose_smoothing_seconds and previous_pose is not None:
                elapsed = now - self.last_seen[key]
                weight = -expm1(-elapsed / self.pose_smoothing_seconds)
                pose = _smooth_pose(previous_pose, track, weight)
            self.smoothed_poses[key] = pose
            self.last_seen[key] = now
            anchor = self.anchors.setdefault(key, pose)
            motion = motion_ratio(anchor, pose)
            still[key] = motion <= config["motion_ratio"]
            self.diagnostics[key] = {
                "motion": motion if motion != float("inf") else None,
                "motion_limit": config["motion_ratio"],
                "phone_overlap": None,
                "distance": None,
            }
            if not still[key]:
                self.anchors[key] = pose
            update("inactivity", (key,), track, still[key], "inactivity_seconds")
            resting_pose = resting(pose)
            update(
                "resting",
                (key,),
                track,
                still[key] and resting_pose,
                "resting_seconds",
            )
            self.diagnostics[key]["resting_pose"] = resting_pose
            for activity in ("inactivity", "resting"):
                window = self.windows[(activity, (key,))]
                target = config[activity + "_seconds"]
                elapsed = 0.0 if window.since is None else now - window.since
                self.diagnostics[key][activity + "_elapsed"] = min(elapsed, target)
                self.diagnostics[key][activity + "_target"] = target
                self.diagnostics[key][activity + "_fired"] = window.fired
            if phones is not None:
                votes = self.votes.setdefault(key, deque())
                overlaps = phone_near(track, phones, config["phone_region_ratio"])
                self.diagnostics[key]["phone_overlap"] = overlaps
                update(
                    "phone_use",
                    (key,),
                    track,
                    supported(
                        votes,
                        now,
                        overlaps,
                        config["phone_k"] * PHONE_TIME_UNIT,
                        config["phone_m"] * PHONE_TIME_UNIT,
                    ),
                    "phone_seconds",
                )
        for a, b in combinations(sorted(tracks, key=lambda t: t.key), 2):
            distance = distance_ratio(a, b)
            for track in (a, b):
                previous = self.diagnostics[track.key]["distance"]
                if previous is None or distance < previous:
                    self.diagnostics[track.key]["distance"] = distance
            update(
                "extended_interaction",
                (a.key, b.key),
                a,
                still[a.key]
                and still[b.key]
                and distance <= config["interaction_distance"],
                "interaction_seconds",
            )
        return hits
