from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_POSE_SMOOTHING_SECONDS = 0.35


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        extra="ignore", hide_input_in_errors=True, env_ignore_empty=True
    )
    inference_service_token: SecretStr = Field(min_length=32)
    api_service_token: SecretStr = Field(min_length=32)
    embedding_encryption_key: SecretStr | None = None
    api_url: str = "http://127.0.0.1:8000"
    model_dir: Path = ROOT / "data"
    pose_weights: str = "yolo11n-pose.pt"
    phone_weights: str = "yolo11n.pt"
    face_model: str = "buffalo_s"
    target_fps: int = Field(default=10, ge=1, le=15)
    minimum_camera_fps: int = Field(default=2, ge=1, le=15)
    active_camera_cap: int = Field(default=6, ge=1, le=64)
    tile_width: int = Field(default=320, ge=64, le=640)
    tile_fps: float = Field(default=2, gt=0, le=10)
    image_size: int = Field(default=640, ge=160, le=960)
    device: str = "auto"
    phone_image_size: int = Field(default=960, ge=640, le=1536)
    phone_confidence: float = Field(default=0.12, gt=0, lt=1)
    phone_crop_padding: float = Field(default=0.2, ge=0, le=1)
    phone_upper_fraction: float = Field(default=0.7, gt=0, le=1)
    phone_check_seconds: float = Field(default=0.3, gt=0)
    keypoint_confidence: float = Field(default=0.45, ge=0, le=1)
    pose_smoothing_seconds: float = Field(
        default=DEFAULT_POSE_SMOOTHING_SECONDS, ge=0, le=2
    )
    quality_window_samples: int = Field(default=60, ge=1, le=600)
    face_min_pixels: int = Field(default=48, ge=16)
    face_min_sharpness: float = Field(default=45, gt=0)
    face_min_confidence: float = Field(default=0.55, ge=0, le=1)
    max_image_bytes: int = Field(default=4194304, ge=1024)
    max_image_pixels: int = Field(default=12000000, ge=1024)
    open_timeout_ms: int = Field(default=4000, ge=250)
    reconnect_max_seconds: float = Field(default=16, ge=1)
    identity_votes: int = Field(default=3, ge=2, le=10)
    template_refresh_seconds: float = Field(default=30, ge=1, le=30)
    retry_feed_seconds: float = Field(default=3, ge=1, le=30)
    match_margin: float = Field(default=0.04, ge=0, le=0.5)
    sample_seconds: float = Field(default=1, ge=0.25)
    recheck_seconds: float = Field(default=15, ge=2)
    event_queue_size: int = Field(default=32, ge=1, le=128)
    max_frame_gap: float = Field(default=3, ge=0.1, le=10)
