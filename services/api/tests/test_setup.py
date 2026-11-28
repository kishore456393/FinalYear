from collections.abc import Iterator
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.core.config import Settings
from app.main import create_app
from app.services.setup import SetupClosed, SetupRejected, SetupService

ORIGIN = "http://localhost:3000"
HEADERS = {"Origin": ORIGIN, "X-CSRF-Protection": "1"}
TOKEN = "synthetic-setup-token"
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
