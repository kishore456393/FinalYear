from collections.abc import Iterator
from secrets import token_hex
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.commands import create_manager
from app.core.config import Settings
from app.main import create_app
from app.services.setup import SetupClosed, SetupRejected, SetupService

ORIGIN = "http://localhost:3000"
HEADERS = {"Origin": ORIGIN, "X-CSRF-Protection": "1"}
TOKEN = token_hex(24)
PASSWORD = "synthetic strong password"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def setup_api() -> Iterator[tuple[TestClient, AsyncMock]]:
    settings = Settings(
        database_url="postgresql+asyncpg://test@localhost/test",
        redis_url="redis://localhost/0",
        setup_token=SecretStr(TOKEN),
        jwt_secret=SecretStr("synthetic signing key " * 2),
        auth_attempts_per_ip=2,
    )
    with TestClient(create_app(settings)) as client:
        service = AsyncMock()
        service.settings = settings
        service.available.return_value = True
        client.app.state.setup = service
        yield client, service


def test_setup_eligibility_and_closed(setup_api: tuple[TestClient, AsyncMock]) -> None:
    client, service = setup_api
    assert client.get("/auth/setup").status_code == 204
    service.available.return_value = False
    assert client.get("/auth/setup").status_code == 404


def test_setup_rejects_wrong_origin_and_rate_limits(
    setup_api: tuple[TestClient, AsyncMock],
) -> None:
    client, service = setup_api
    body = {"email": "synthetic@example.test", "password": PASSWORD, "token": TOKEN}
    assert (
        client.post(
            "/auth/setup", headers={**HEADERS, "Origin": "http://evil.test"}, json=body
        ).status_code
        == 403
    )
    assert client.post("/auth/setup", headers=HEADERS, json=body).status_code == 204
    assert client.post("/auth/setup", headers=HEADERS, json=body).status_code == 429
    assert service.create.await_count == 1


@pytest.mark.parametrize(
    ("error", "status"), [(SetupRejected, 400), (SetupClosed, 404)]
)
def test_setup_errors_hide_secrets(
    setup_api: tuple[TestClient, AsyncMock],
    caplog: pytest.LogCaptureFixture,
    error: type[Exception],
    status: int,
) -> None:
    client, service = setup_api
    service.create.side_effect = error
    response = client.post(
        "/auth/setup",
        headers=HEADERS,
        json={"email": "synthetic@example.test", "password": PASSWORD, "token": TOKEN},
    )
    assert response.status_code == status
    assert TOKEN not in response.text + caplog.text
    assert PASSWORD not in response.text + caplog.text


@pytest.mark.parametrize(
    "token,password",
    [
        ("incorrect", PASSWORD),
        (TOKEN, "short"),
        (TOKEN, "passwordpassword"),
    ],
)
@pytest.mark.anyio
async def test_invalid_setup_does_not_open_a_transaction(
    token: str, password: str
) -> None:
    settings = Settings(
        database_url="postgresql+asyncpg://test@localhost/test",
        redis_url="redis://localhost/0",
        setup_token=SecretStr(TOKEN),
        jwt_secret=SecretStr("synthetic signing key " * 2),
    )
    sessions = AsyncMock()
    service = SetupService(settings, sessions)
    service.available = AsyncMock(return_value=True)
    with pytest.raises(SetupRejected):
        await service.create(token, "synthetic@example.test", password)
    sessions.begin.assert_not_called()


@pytest.mark.parametrize(
    "token",
    [
        "synthetic-short",
        "change-me",
        "generate-a-long-random-string",
        "test",
        "synthetic-placeholder-" * 2,
        "a" * 40,
    ],
)
def test_weak_configured_token_disables_setup(
    token: str, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    settings = setup_settings(token)
    monkeypatch.setattr(
        "app.services.setup.setup_state",
        AsyncMock(return_value=SimpleNamespace(completed=False)),
    )
    monkeypatch.setattr("app.services.setup.has_users", AsyncMock(return_value=False))
    with TestClient(create_app(settings)) as client:
        client.app.state.setup.sessions = MagicMock()
        status = client.get("/auth/setup")
        response = client.post(
            "/auth/setup",
            headers=HEADERS,
            json={
                "email": "synthetic@example.test",
                "token": token,
                "password": PASSWORD,
            },
        )
    assert status.status_code == response.status_code == 404
    assert "SETUP_TOKEN must be at least 32 characters" in caplog.text
    assert token not in status.text + response.text
    assert all(
        token not in record.getMessage()
        for record in caplog.records
        if record.name == "app.services.setup"
    )
    assert PASSWORD not in caplog.text + response.text


def setup_settings(token: str | None) -> Settings:
    return Settings(
        database_url="postgresql+asyncpg://test@localhost/test",
        redis_url="redis://localhost/0",
        setup_token=SecretStr(token) if token is not None else None,
        jwt_secret=SecretStr("synthetic signing key " * 2),
    )


def test_setup_closed_without_token_still_starts() -> None:
    with TestClient(create_app(setup_settings(None))) as client:
        assert client.get("/health").status_code == 200
        assert client.get("/auth/setup").status_code == 404


def test_strong_setup_token_creates_manager(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    state = SimpleNamespace(completed=False, org_id=None)
    monkeypatch.setattr("app.services.setup.setup_state", AsyncMock(return_value=state))
    monkeypatch.setattr("app.services.setup.has_users", AsyncMock(return_value=False))
    sessions = MagicMock()
    database = sessions.begin.return_value.__aenter__.return_value
    database.add = MagicMock()
    database.get = AsyncMock(return_value=None)
    database.flush = AsyncMock()
    with TestClient(create_app(setup_settings(TOKEN))) as client:
        client.app.state.setup.sessions = sessions
        assert client.get("/auth/setup").status_code == 204
        response = client.post(
            "/auth/setup",
            headers=HEADERS,
            json={
                "email": "synthetic@example.test",
                "token": TOKEN,
                "password": PASSWORD,
            },
        )
    assert response.status_code == 204
    assert state.completed
    assert database.add.call_count == 2
    assert TOKEN not in caplog.text + response.text
    assert PASSWORD not in caplog.text + response.text


@pytest.mark.parametrize(
    "password", ["short", "PASSWORDPASSWORD", "QwErTyUiOpAsDfGh", "x" * 129]
)
@pytest.mark.anyio
async def test_both_manager_creation_paths_reject_weak_passwords(
    password: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(create_manager, "getpass", lambda _prompt: password)
    with pytest.raises(create_manager.BootstrapError):
        create_manager.read_password()

    sessions = MagicMock()
    service = SetupService(setup_settings(TOKEN), sessions)
    service.available = AsyncMock(return_value=True)
    with pytest.raises(SetupRejected):
        await service.create(TOKEN, "synthetic@example.test", password)
    sessions.begin.assert_not_called()
