from dataclasses import dataclass
from functools import cached_property
from io import BytesIO
from pathlib import Path
from threading import Lock
from typing import Literal
from urllib.parse import urlsplit

import cv2
import numpy as np
from PIL import Image
from pydantic import BaseModel, ConfigDict, Field, SecretStr, model_validator

from .config import Settings

Frame = np.ndarray
SourceType = Literal["file", "webcam", "http", "rtsp"]


class Source(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    source_type: SourceType
    source: SecretStr = Field(min_length=1, max_length=2048)

    @model_validator(mode="after")
    def validate_source(self) -> "Source":
        value = self.source.get_secret_value()
        if self.source_type == "webcam":
            valid = value.isascii() and value.isdigit() and len(value) <= 2
        elif self.source_type == "file":
            path = Path(value)
            valid = (
                path.is_absolute()
                and not value.startswith(("//", chr(92) * 2))
                and path.suffix.lower()
                in {".avi", ".mp4", ".m4v", ".mov", ".mkv", ".webm"}
            )
        else:
            url = urlsplit(value)
            valid = (
                url.scheme
                in (
                    {"http", "https"}
                    if self.source_type == "http"
                    else {"rtsp", "rtsps"}
                )
                and bool(url.hostname)
                and not url.fragment
            )
        if not valid:
            raise ValueError("Invalid source.")
        return self


def open_source(spec: Source, config: Settings) -> cv2.VideoCapture:
    value = spec.source.get_secret_value()
    if spec.source_type == "webcam":
        return cv2.VideoCapture(int(value), cv2.CAP_DSHOW)
    return cv2.VideoCapture(
        value,
        cv2.CAP_FFMPEG,
        [
            cv2.CAP_PROP_OPEN_TIMEOUT_MSEC,
            config.open_timeout_ms,
            cv2.CAP_PROP_READ_TIMEOUT_MSEC,
            config.open_timeout_ms,
        ],
    )


def jpeg(frame: Frame) -> bytes:
    ok, encoded = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
    if not ok:
        raise ValueError("Image encoding failed.")
    return encoded.tobytes()


def decode_image(data: bytes, config: Settings) -> Frame:
    with Image.open(BytesIO(data), formats=("JPEG", "PNG")) as image:
        if (
            image.format not in {"JPEG", "PNG"}
            or image.width * image.height > config.max_image_pixels
        ):
            raise ValueError("Unsupported image.")
        return cv2.cvtColor(np.asarray(image.convert("RGB")), cv2.COLOR_RGB2BGR)


class FaceRejected(ValueError):
    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__("Face quality too low.")


class Faces:
    def __init__(self, config: Settings) -> None:
        self.config = config
        self.lock = Lock()

    @cached_property
    def analyzer(self):
        from insightface.app import FaceAnalysis

        analysis = FaceAnalysis(
            name=self.config.face_model,
            root=str(self.config.model_dir),
            providers=["CPUExecutionProvider"],
            allowed_modules=["detection", "recognition"],
        )
        analysis.prepare(ctx_id=-1, det_size=(640, 640))
        return analysis

    def embed(self, frame: Frame) -> tuple[list[float], float]:
        with self.lock:
            faces = self.analyzer.get(frame)
        if len(faces) != 1:
            raise FaceRejected("multiple" if faces else "missing")
        face = faces[0]
        x, y, right, bottom = map(int, face.bbox)
        crop = frame[max(0, y) : bottom, max(0, x) : right]
        quality = float(face.det_score)
        if crop.size == 0 or min(crop.shape[:2]) < self.config.face_min_pixels:
            raise FaceRejected("small")
        if quality < self.config.face_min_confidence:
            raise FaceRejected("uncertain")
        if cv2.Laplacian(crop, cv2.CV_64F).var() < self.config.face_min_sharpness:
            raise FaceRejected("blurred")
        return face.normed_embedding.tolist(), quality


@dataclass
class Track:
    key: int
    box: tuple[int, int, int, int]
    points: list[tuple[float, float] | None]
    confidence: float


class Detector:
    def __init__(self, config: Settings) -> None:
        import torch
        from ultralytics import YOLO

        self.config = config
        self.device = (
            ("cuda:0" if torch.cuda.is_available() else "cpu")
            if config.device == "auto"
            else config.device
        )
        self.pose = YOLO(str(config.model_dir / config.pose_weights))
        self.phone = YOLO(str(config.model_dir / config.phone_weights))
        self.next_phone_check = 0.0

    def phone_boxes(self, frame: Frame, tracks: list[Track]) -> list[list[float]]:
        height, width = frame.shape[:2]
        boxes = []
        for track in tracks:
            x, y, right, bottom = track.box
            w, h = right - x, bottom - y
            pad = self.config.phone_crop_padding
            left = max(0, x - round(w * pad))
            top = max(0, y - round(h * pad))
            end_x = min(width, right + round(w * pad))
            end_y = min(height, y + round(h * (self.config.phone_upper_fraction + pad)))
            if end_x <= left or end_y <= top:
                continue
            result = self.phone(
                frame[top:end_y, left:end_x],
                classes=[67],
                imgsz=self.config.phone_image_size,
                conf=self.config.phone_confidence,
                device=self.device,
                verbose=False,
            )[0]
            for x1, y1, x2, y2 in result.boxes.xyxy.tolist():
                boxes.append([left + x1, top + y1, left + x2, top + y2])
        return boxes

    def detect(
        self, frame: Frame, timestamp: float
    ) -> tuple[list[Track], list[list[float]] | None]:
        kwargs = {
            "imgsz": self.config.image_size,
            "device": self.device,
            "verbose": False,
        }
        result = self.pose.track(
            frame, persist=True, tracker="bytetrack.yaml", **kwargs
        )[0]
        tracks = []
        if result.boxes.id is not None and result.keypoints is not None:
            for key, box, score, points in zip(
                result.boxes.id.int().tolist(),
                result.boxes.xyxy.int().tolist(),
                result.boxes.conf.tolist(),
                result.keypoints.data.tolist(),
                strict=True,
            ):
                visible = [
                    (x, y) if confidence >= self.config.keypoint_confidence else None
                    for x, y, confidence in points
                ]
                tracks.append(Track(key, tuple(box), visible, score))
        phones = None
        if timestamp + 1e-8 >= self.next_phone_check:
            interval = self.config.phone_check_seconds
            self.next_phone_check = (int((timestamp + 1e-8) / interval) + 1) * interval
            phones = self.phone_boxes(frame, tracks)
        return tracks, phones


def annotate(frame: Frame, tracks: list[Track], labels: dict[int, str] | None) -> Frame:
    output = frame.copy()
    for track in tracks:
        x, y, r, b = track.box
        cv2.rectangle(output, (x, y), (r, b), (124, 220, 175), 2)
        for point in track.points:
            if point:
                cv2.circle(output, tuple(map(int, point)), 3, (76, 190, 248), -1)
        label = (
            labels.get(track.key, f"#{track.key} Unidentified")
            if labels is not None
            else f"#{track.key}"
        )
        (width, _), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.48, 1)
        left = min(max(0, x), max(0, output.shape[1] - width))
        cv2.putText(
            output,
            label,
            (left, max(18, y - 5)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.48,
            (255, 255, 255),
            2,
        )
    return output
