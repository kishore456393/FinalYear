import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_settings_use_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://test@localhost/test")
    monkeypatch.setenv("REDIS_URL", "redis://localhost/0")
    assert Settings().app_env == "test"


def test_invalid_url_error_hides_input(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "invalid://test:test-secret@localhost/test")
    monkeypatch.setenv("REDIS_URL", "redis://localhost/0")
    with pytest.raises(ValidationError, match="Invalid connection URL") as error:
        Settings()
    assert "test-secret" not in str(error.value)
