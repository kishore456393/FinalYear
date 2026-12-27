from pathlib import PureWindowsPath
from typing import Literal
from urllib.parse import urlsplit
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, SecretStr, model_validator

SourceType = Literal["webcam", "file", "http", "rtsp"]


class Region(BaseModel):
    station_id: UUID
    left: float = Field(ge=0, lt=1)
    top: float = Field(ge=0, lt=1)
    right: float = Field(gt=0, le=1)
    bottom: float = Field(gt=0, le=1)

    @model_validator(mode="after")
    def rectangle(self) -> "Region":
        if self.right <= self.left or self.bottom <= self.top:
            raise ValueError("Empty region")
        return self


class CameraInput(BaseModel):
    model_config = ConfigDict(
        extra="forbid", str_strip_whitespace=True, hide_input_in_errors=True
    )
    name: str = Field(min_length=1, max_length=100)
    source_type: SourceType
    regions: list[Region] = Field(default_factory=list, max_length=64)
    mode: Literal["single", "several"] = "single"
    station_id: UUID | None = None
    area_id: UUID | None = None
    source: SecretStr | None = Field(default=None, max_length=2048)

    @model_validator(mode="after")
    def valid(self) -> "CameraInput":
        if self.regions and self.mode != "several":
            raise ValueError("Regions require several mode")
        if self.mode == "several" and self.station_id is not None:
            raise ValueError("Assign stations using regions.")
        if self.source is None:
            return self
        value = self.source.get_secret_value()
        if self.source_type == "webcam":
            ok = value.isascii() and value.isdigit() and len(value) <= 2
        elif self.source_type == "file":
            path = PureWindowsPath(value)
            ok = (
                path.is_absolute()
                and not value.startswith((chr(92) * 2, "//"))
                and path.suffix.lower()
                in {".avi", ".mp4", ".m4v", ".mov", ".mkv", ".webm"}
            )
        else:
            url = urlsplit(value)
            ok = (
                bool(url.hostname)
                and url.scheme
                in (
                    {"http", "https"}
                    if self.source_type == "http"
                    else {"rtsp", "rtsps"}
                )
                and not url.fragment
            )
        if not ok:
            raise ValueError("Invalid source.")
        return self

    def label(self) -> str:
        if self.source_type == "file":
            return "Local video file"
        if self.source_type == "webcam":
            return "Local webcam"
        url = urlsplit(self.source.get_secret_value())
        return f"{url.scheme}://{url.hostname}"


class TrackMatch(BaseModel):
    best_score: float | None
    votes: int


class RuleDiagnostic(BaseModel):
    motion: float | None
    phone_overlap: bool | None
    distance: float | None
    motion_limit: float | None = None
    resting_pose: bool | None = None
    inactivity_elapsed: float | None = None
    inactivity_target: float | None = None
    inactivity_fired: bool | None = None
    resting_elapsed: float | None = None
    resting_target: float | None = None
    resting_fired: bool | None = None


class FaceQuality(BaseModel):
    usable: int = 0
    small: int = 0
    blurred: int = 0
    missing: int = 0
    multiple: int = 0
    uncertain: int = 0
    error: int = 0


class CameraView(BaseModel):
    face_quality: FaceQuality = Field(default_factory=FaceQuality)
    references_ready: bool | None = None
    frame_age_seconds: float | None = None
    reconnects: int = 0
    cpu_percent: float | None = None
    ram_percent: float | None = None
    stale: bool = False
    regions: list[Region]
    mode: Literal["single", "several"]
    station_id: UUID | None
    area_id: UUID
    id: UUID
    name: str
    source_type: SourceType
    source_label: str
    status: str
    fps: float = 0
    latency_ms: float = 0
    gpu_memory_mb: float = 0
    matches: dict[int, TrackMatch] = Field(default_factory=dict)
    rules: dict[int, RuleDiagnostic] = Field(default_factory=dict)
    rules_ready: bool | None = None


class MediaGrant(BaseModel):
    url: str
    expires_at: int
