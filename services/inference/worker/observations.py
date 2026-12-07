"""Short-lived direct observations. Propagated labels never become new evidence."""

from dataclasses import dataclass
from threading import Lock
from uuid import UUID


@dataclass(frozen=True)
class Sighting:
    org: UUID
    department: UUID
    camera: UUID
    track: int
    station: str | None
    employee: str | None
    score: float
    expires: float


def station_at(
    station: UUID | None, regions: list[dict], x: float, y: float
) -> str | None:
    if station:
        return str(station)
    matches = {
        r["station_id"]
        for r in regions
        if r["left"] <= x <= r["right"] and r["top"] <= y <= r["bottom"]
    }
    return matches.pop() if len(matches) == 1 else None


def resolve(
    subject: Sighting, observations: list[Sighting], now: float, eligible: set[str]
) -> tuple[str | None, float, bool]:
    active = [s for s in observations if s.org == subject.org and s.expires > now]
    peers = [
        s
        for s in active
        if subject.station
        and s.station == subject.station
        and s.department == subject.department
    ]
    ambiguous = len({s.camera for s in peers}) != len(peers)
    names = {s.employee for s in peers if s.employee in eligible}
    if ambiguous or len(names) > 1:
        return subject.employee, subject.score, True
    employee = subject.employee or next(iter(names), None)
    if employee and any(
        s.department != subject.department and s.employee == employee for s in active
    ):
        return None, 0, True
    if employee not in eligible:
        return None, 0, False
    score = max(
        (s.score for s in peers if s.employee == employee), default=subject.score
    )
    return employee, score, False


class Observations:
    def __init__(self) -> None:
        self.lock = Lock()
        self.frames: dict[UUID, list[Sighting]] = {}

    def replace(self, key: UUID, frame: list[Sighting]) -> list[Sighting]:
        with self.lock:
            if frame:
                self.frames[key] = frame
            else:
                self.frames.pop(key, None)
            return [s for items in self.frames.values() for s in items]
