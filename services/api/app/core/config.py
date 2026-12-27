from pathlib import Path
from urllib.parse import urlsplit
from uuid import UUID

from pydantic import Field, SecretStr, ValidationInfo, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(hide_input_in_errors=True, env_ignore_empty=True)

    coverage_poll_seconds: float = Field(default=5, ge=1, le=300)
    retention_job_seconds: float = Field(default=86400, ge=60)
    app_env: str = "development"
    cookie_secure: bool = True
    database_url: SecretStr
    redis_url: SecretStr
    readiness_timeout_seconds: float = Field(default=2, gt=0, allow_inf_nan=False)
    frontend_origin: str = "http://localhost:3000"
    auth_org_id: UUID | None = None
    jwt_secret: SecretStr | None = None
    setup_token: SecretStr | None = None
    inference_url: str = "http://host.docker.internal:8001"
    media_ttl_seconds: int = Field(default=120, ge=15, le=300)
    evidence_dir: Path = Path("/var/lib/workplace/evidence")
    inference_service_token: SecretStr | None = Field(default=None, min_length=32)
    api_service_token: SecretStr | None = Field(default=None, min_length=32)
    embedding_encryption_key: SecretStr | None = None
    event_overhead_bytes: int = Field(default=65_536, ge=1024, le=1_048_576)
    max_image_bytes: int = Field(default=4_194_304, ge=1024)
    auth_access_ttl_min: int = Field(default=10, ge=1, le=10)
    auth_refresh_ttl_hours: int = Field(default=8, ge=1, le=8)
    auth_window_seconds: int = Field(default=60, ge=1)
    auth_attempts_per_account: int = Field(default=5, ge=1)
    auth_attempts_per_ip: int = Field(default=30, ge=1)
    auth_attempts_total: int = Field(default=300, ge=1)
    auth_max_concurrent_checks: int = Field(default=2, ge=1)

    @field_validator("database_url", "redis_url")
    @classmethod
    def validate_url(cls, value: SecretStr, info: ValidationInfo) -> SecretStr:
        expected = (
            {"postgresql+asyncpg"}
            if info.field_name == "database_url"
            else {"redis", "rediss"}
        )
        try:
            url = urlsplit(value.get_secret_value())
            valid = url.scheme in expected and bool(url.hostname)
            _ = url.port
        except ValueError:
            valid = False
        if not valid:
            raise ValueError("Invalid connection URL")
        return value

    @model_validator(mode="after")
    def validate_auth_settings(self) -> "Settings":
        origin = urlsplit(self.frontend_origin)
        if (
            origin.scheme not in {"http", "https"}
            or not origin.hostname
            or origin.port == 0
            or origin.username is not None
            or self.frontend_origin != f"{origin.scheme}://{origin.netloc}"
        ):
            raise ValueError("FRONTEND_ORIGIN must be an HTTP or HTTPS origin")
        if not self.cookie_secure and (
            self.app_env not in {"development", "test"}
            or origin.hostname not in {"localhost", "127.0.0.1", "::1"}
        ):
            raise ValueError("COOKIE_SECURE=false is limited to local development")
        if self.auth_org_id is not None and (
            self.jwt_secret is None
            or len(self.jwt_secret.get_secret_value().encode()) < 32
        ):
            raise ValueError(
                "JWT_SECRET must contain at least 32 bytes to enable login"
            )
        return self
