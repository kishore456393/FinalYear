from urllib.parse import urlsplit

from pydantic import Field, SecretStr, ValidationInfo, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(hide_input_in_errors=True)

    app_env: str = "development"
    cookie_secure: bool = True
    database_url: SecretStr
    redis_url: SecretStr
    readiness_timeout_seconds: float = Field(default=2, gt=0, allow_inf_nan=False)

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
