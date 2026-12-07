"""Round-robin access to one GPU model pair, with tracking state per stream."""

from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from threading import Condition, Event
from time import monotonic
from uuid import UUID

from .config import Settings
from .vision import Detector, Frame, Track


def frame_rate(total: float, minimum: float, count: int) -> float:
    if total <= 0 or minimum <= 0 or count < 1:
        raise ValueError("Positive frame rates and camera count required.")
    return max(minimum, total / count) if count > 1 else total


def next_camera(
    order: Sequence[UUID], ready: set[UUID], previous: UUID | None
) -> UUID | None:
    start = order.index(previous) + 1 if previous in order else 0
    for offset in range(len(order)):
        key = order[(start + offset) % len(order)]
        if key in ready:
            return key
    return None


class FrameBudget:
    def __init__(self, config: Settings) -> None:
        self.config = config
        self.condition = Condition()
        self.executor = ThreadPoolExecutor(
            max_workers=1, thread_name_prefix="inference"
        )
        self.order: list[UUID] = []
        self.ready: set[UUID] = set()
        self.previous: UUID | None = None
        self.busy = False
        self.next_at = 0.0
        self.detector: Detector | None = None

    def register(self, key: UUID) -> None:
        with self.condition:
            self.order.append(key)
            self.condition.notify_all()

    def unregister(self, key: UUID) -> None:
        with self.condition:
            self.order.remove(key)
            self.ready.discard(key)
            self.condition.notify_all()

    def rate(self) -> float:
        with self.condition:
            return frame_rate(
                self.config.target_fps,
                self.config.minimum_camera_fps,
                max(1, len(self.order)),
            )

    def acquire(self, key: UUID, stop: Event) -> Detector:
        with self.condition:
            self.ready.add(key)
            self.condition.notify_all()
            while not stop.is_set():
                delay = self.next_at - monotonic()
                if (
                    not self.busy
                    and delay <= 0
                    and next_camera(self.order, self.ready, self.previous) == key
                ):
                    self.ready.remove(key)
                    self.previous = key
                    interval = 1 / (len(self.order) * self.rate())
                    self.next_at = max(
                        self.next_at + interval,
                        monotonic() - interval * (len(self.order) - 1),
                    )
                    self.busy = True
                    break
                self.condition.wait(timeout=min(0.2, delay) if delay > 0 else 0.2)
            else:
                self.ready.discard(key)
                raise ValueError("Stopped")
        try:
            if self.detector is None:
                self.detector = self.executor.submit(Detector, self.config).result()
            return self.detector
        except Exception:
            self.release()
            raise

    def release(self) -> None:
        with self.condition:
            self.busy = False
            self.condition.notify_all()


class StreamDetector:
    """Ultralytics keeps ByteTrack on the predictor. Swap its trackers under the model lock."""

    def __init__(self, budget: FrameBudget, key: UUID, stop: Event) -> None:
        self.budget = budget
        self.key = key
        self.stop = stop
        self.device = "cpu"
        self.reset()

    def reset(self) -> None:
        self.trackers: list = []
        self.next_phone_check = 0.0

    def detect(
        self, frame: Frame, timestamp: float
    ) -> tuple[list[Track], list[list[float]] | None]:
        detector = self.budget.acquire(self.key, self.stop)
        try:
            return self.budget.executor.submit(
                self._detect, detector, frame, timestamp
            ).result()
        finally:
            self.budget.release()

    def _detect(
        self, detector: Detector, frame: Frame, timestamp: float
    ) -> tuple[list[Track], list[list[float]] | None]:
        if detector.pose.predictor is not None:
            detector.pose.predictor.trackers = self.trackers
        detector.next_phone_check = self.next_phone_check
        result = detector.detect(frame, timestamp)
        self.trackers = detector.pose.predictor.trackers
        self.next_phone_check = detector.next_phone_check
        self.device = detector.device
        return result
