from dataclasses import dataclass, field
from threading import Condition, Event, Lock, Thread
from time import monotonic
from uuid import UUID

import cv2

from .config import Settings
from .events import Publisher, Session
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
    ) -> None:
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
        self.latest: bytes | None = None
        self.thread = Thread(target=self.run, daemon=True)

    def next_frame(self, sequence: int) -> tuple[int, bytes | None]:
        with self.changed:
            self.changed.wait_for(
                lambda: self.stop.is_set() or self.metrics.frames > sequence, timeout=2
            )
            return (
                self.metrics.frames,
                self.latest if self.metrics.frames > sequence else None,
            )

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
                self.latest = None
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

        detector = Detector(self.config)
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
                    detector.pose.predictor = None
                    detector.next_phone_check = 0.0
                    file_index = 0
                    next_sample = 0.0
                    session = Session(self.config, self.org, self.faces)
                    previous = 0.0
                    continue
                raise ValueError("Stream interrupted.")
            timestamp = start
            if file_fps is not None:
                timestamp = file_index / file_fps
                file_index += 1
                if timestamp + 1e-8 < next_sample:
                    continue
                next_sample += 1 / self.config.target_fps
            tracks, phones = detector.detect(frame, timestamp)
            if self.refresh_templates.is_set():
                self.refresh_templates.clear()
                session.refresh_at = 0.0
            names, hits = session.analyze(
                start, frame, tracks, phones, rule_time=timestamp
            )
            output = jpeg(annotate(frame, tracks, names))
            if hits:
                # The manager can correct or withdraw a database identity later.
                snapshot = jpeg(annotate(frame, tracks, None))
                for hit in hits:
                    self.publisher.offer(session.event(self.key, hit), snapshot)
            elapsed = monotonic() - start
            with self.changed:
                self.latest = output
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
            self.stop.wait(max(0, 1 / self.config.target_fps - elapsed))


class Cameras:
    def __init__(self, config: Settings, faces: Faces, publisher: Publisher) -> None:
        self.config = config
        self.faces = faces
        self.publisher = publisher
        self.lock = Lock()
        self.current: CameraWorker | None = None

    def start(self, key: UUID, org: UUID, source: Source) -> None:
        with self.lock:
            if self.current is not None:
                if self.current.key == key and not self.current.stop.is_set():
                    return
                raise ValueError("Stop the active camera first.")
            worker = CameraWorker(
                key, org, source, self.config, self.faces, self.publisher
            )
            self.current = worker
            worker.thread.start()

    def stop(self, key: UUID) -> None:
        with self.lock:
            if self.current is None or key != self.current.key:
                return
            self.current.stop.set()
            self.current.thread.join(timeout=self.config.open_timeout_ms / 1000 + 10)
            if self.current.thread.is_alive():
                raise ValueError("Camera is still stopping.")
            self.current = None
