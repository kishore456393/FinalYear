from dataclasses import dataclass, field
from threading import Condition, Event, Lock, Thread
from time import monotonic
from uuid import UUID

import cv2

from .config import Settings
from .events import Publisher, Session
from .scheduler import FrameBudget, StreamDetector
from .vision import Detector, Faces, Source, annotate, jpeg, open_source


@dataclass
class Metrics:
    status: str = "starting"
    fps: float = 0
    latency_ms: float = 0
    gpu_memory_mb: float = 0
    tracks: int = 0
    frames: int = 0
    reconnects: int = 0
    matches: dict[int, dict[str, float | int | None]] = field(default_factory=dict)
    rules: dict[int, dict[str, float | bool | None]] = field(default_factory=dict)


class CameraWorker:
    def __init__(
        self,
        key: UUID,
        org: UUID,
        source: Source,
        config: Settings,
        faces: Faces,
        publisher: Publisher,
        budget: FrameBudget | None = None,
    ) -> None:
        self.budget = budget
        self.key = key
        self.org = org
        self.source = source
        self.config = config
        self.faces = faces
        self.publisher = publisher
        self.stop = Event()
        self.refresh_templates = Event()
        self.changed = Condition()
        self.metrics = Metrics()
        self.tile: bytes | None = None
        self.tile_at = 0.0
        self.tile_sequence = 0
        self.latest: bytes | None = None
        self.thread = Thread(target=self.run, daemon=True)

    def next_frame(self, sequence: int, tile: bool = False) -> tuple[int, bytes | None]:
        with self.changed:
            self.changed.wait_for(
                lambda: (
                    self.stop.is_set()
                    or (self.tile_sequence if tile else self.metrics.frames) > sequence
                ),
                timeout=2,
            )
            current = self.tile_sequence if tile else self.metrics.frames
            image = self.tile if tile else self.latest
            return current, image if current > sequence else None

    def run(self) -> None:
        delay = 1.0
        while not self.stop.is_set():
            cap = None
            try:
                cap = open_source(self.source, self.config)
                if not cap.isOpened():
                    raise ValueError("Source unavailable.")
                self.process(cap)
                delay = 1.0
            except (OSError, ValueError, RuntimeError, ImportError, cv2.error):
                self.metrics.status = "error"
                self.latest = self.tile = None
                self.metrics.fps = 0
                self.metrics.reconnects += 1
            finally:
                if cap is not None:
                    cap.release()
            self.stop.wait(delay)
            delay = min(delay * 2, self.config.reconnect_max_seconds)
        self.latest = None
        self.metrics.status = "offline"
        with self.changed:
            self.changed.notify_all()

    def process(self, cap: cv2.VideoCapture) -> None:
        import torch

        detector = (
            StreamDetector(self.budget, self.key, self.stop)
            if self.budget
            else Detector(self.config)
        )
        session = Session(self.config, self.org, self.faces)
        previous = 0.0
        file_fps = (
            cap.get(cv2.CAP_PROP_FPS) if self.source.source_type == "file" else None
        )
        if file_fps is not None and not file_fps > 0:
            raise ValueError("File frame rate unavailable.")
        file_index = 0
        next_sample = 0.0
        while not self.stop.is_set():
            start = monotonic()
            ok, frame = cap.read()
            if not ok:
                if self.source.source_type == "file" and previous:
                    cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                    # File rewind starts a new track session.
                    if isinstance(detector, StreamDetector):
                        detector.reset()
                    else:
                        detector.pose.predictor = None
                        detector.next_phone_check = 0.0
                    file_index = 0
                    next_sample = 0.0
                    session = Session(self.config, self.org, self.faces)
                    previous = 0.0
                    continue
                raise ValueError("Stream interrupted.")
            target_fps = self.budget.rate() if self.budget else self.config.target_fps
            timestamp = start
            if file_fps is not None:
                timestamp = file_index / file_fps
                file_index += 1
                if timestamp + 1e-8 < next_sample:
                    continue
                next_sample += 1 / target_fps
            tracks, phones = detector.detect(frame, timestamp)
            if self.refresh_templates.is_set():
                self.refresh_templates.clear()
                session.refresh_at = 0.0
            names, hits = session.analyze(
                start, frame, tracks, phones, rule_time=timestamp
            )
            annotated = annotate(frame, tracks, names)
            output = jpeg(annotated)
            tile = None
            if start >= self.tile_at:
                height, width = annotated.shape[:2]
                tw = min(width, self.config.tile_width)
                tile = jpeg(
                    cv2.resize(
                        annotated,
                        (tw, max(1, round(height * tw / width))),
                        interpolation=cv2.INTER_AREA,
                    )
                )
                self.tile_at = start + 1 / self.config.tile_fps
            if hits:
                # The manager can correct or withdraw a database identity later.
                snapshot = jpeg(annotate(frame, tracks, None))
                for hit in hits:
                    self.publisher.offer(session.event(self.key, hit), snapshot)
            elapsed = monotonic() - start
            with self.changed:
                self.latest = output
                if tile is not None:
                    self.tile = tile
                    self.tile_sequence += 1
                self.metrics.status = "online"
                self.metrics.frames += 1
                self.metrics.tracks = len(tracks)
                self.metrics.rules = session.rules.diagnostics
                self.metrics.matches = {
                    key: {"best_score": state.best_score, "votes": state.votes}
                    for key, state in session.ids.tracks.items()
                }
                self.metrics.latency_ms = round(elapsed * 1000, 2)
                self.metrics.fps = round(1 / (start - previous), 2) if previous else 0
                self.metrics.gpu_memory_mb = (
                    round(torch.cuda.memory_reserved() / 1048576, 1)
                    if detector.device != "cpu"
                    else 0
                )
                self.changed.notify_all()
            previous = start
            if self.budget is None:
                self.stop.wait(max(0, 1 / target_fps - elapsed))


class Cameras:
    def __init__(self, config: Settings, faces: Faces, publisher: Publisher) -> None:
        self.config = config
        self.faces = faces
        self.publisher = publisher
        self.lock = Lock()
        self.budget = FrameBudget(config)
        self.workers: dict[UUID, CameraWorker] = {}
        self.active: set[UUID] = set()

    def _promote(self) -> None:
        for key, worker in self.workers.items():
            if len(self.active) >= self.config.active_camera_cap:
                break
            if key in self.active:
                continue
            self.budget.register(key)
            self.active.add(key)
            worker.metrics.status = "starting"
            worker.thread.start()

    def snapshots(self) -> list[CameraWorker]:
        with self.lock:
            return list(self.workers.values())

    def get(self, key: UUID) -> CameraWorker | None:
        with self.lock:
            return self.workers.get(key)

    def start(self, key: UUID, org: UUID, source: Source) -> str:
        with self.lock:
            if key not in self.workers:
                worker = CameraWorker(
                    key,
                    org,
                    source,
                    self.config,
                    self.faces,
                    self.publisher,
                    self.budget,
                )
                worker.metrics.status = "waiting"
                self.workers[key] = worker
                self._promote()
            return self.workers[key].metrics.status

    def stop(self, key: UUID) -> None:
        with self.lock:
            worker = self.workers.get(key)
            if worker is None:
                return
            worker.stop.set()
            if key in self.active:
                worker.thread.join(timeout=self.config.open_timeout_ms / 1000 + 10)
                if worker.thread.is_alive():
                    raise ValueError("Camera is still stopping.")
                self.active.remove(key)
                self.budget.unregister(key)
            del self.workers[key]
            self._promote()
