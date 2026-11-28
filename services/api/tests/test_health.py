import asyncio
import json
from collections.abc import Iterator
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient
from redis.exceptions import RedisError

from app.core.config import Settings
from app.main import create_app


@pytest.fixture
def client() -> Iterator[TestClient]:
    app = create_app(
        Settings(
            database_url="postgresql+asyncpg://test@localhost/test",
            redis_url="redis://localhost/0",
            readiness_timeout_seconds=0.01,
        )
    )
    with TestClient(app) as client:
        yield client


def test_health_during_outage(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    repository = client.app.state.readiness
    repository.postgres_ok = AsyncMock(side_effect=OSError)
    repository.redis_ok = AsyncMock(side_effect=RedisError)
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    repository.postgres_ok.assert_not_awaited()
    repository.redis_ok.assert_not_awaited()
    record = json.loads(caplog.records[-1].getMessage())
    assert record["request_id"] == response.headers["X-Request-ID"]
    assert record["status"] == 200


def test_ready_when_dependencies_respond(client: TestClient) -> None:
    repository = client.app.state.readiness
    repository.postgres_ok = AsyncMock(return_value=True)
    repository.redis_ok = AsyncMock(return_value=True)
    response = client.get("/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready"}
    repository.postgres_ok.assert_awaited_once()
    repository.redis_ok.assert_awaited_once()


@pytest.mark.parametrize(
    ("dependency", "error"), [("postgres_ok", OSError), ("redis_ok", RedisError)]
)
def test_ready_hides_dependency_errors(
    client: TestClient, caplog: pytest.LogCaptureFixture, dependency: str, error: type
) -> None:
    repository = client.app.state.readiness
    repository.postgres_ok = AsyncMock(return_value=True)
    repository.redis_ok = AsyncMock(return_value=True)
    setattr(repository, dependency, AsyncMock(side_effect=error("test-secret")))
    response = client.get("/ready")
    assert response.status_code == 503
    assert response.json() == {"status": "unavailable"}
    assert "test-secret" not in response.text + caplog.text


def test_ready_times_out(client: TestClient) -> None:
    async def never_respond() -> bool:
        await asyncio.Event().wait()
        return True

    repository = client.app.state.readiness
    repository.postgres_ok = AsyncMock(side_effect=never_respond)
    repository.redis_ok = AsyncMock(return_value=True)
    assert client.get("/ready").status_code == 503


def test_unexpected_error_is_safe(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    repository = client.app.state.readiness
    repository.postgres_ok = AsyncMock(side_effect=RuntimeError("test-secret"))
    repository.redis_ok = AsyncMock(return_value=True)
    response = TestClient(client.app, raise_server_exceptions=False).get("/ready")
    assert response.status_code == 500
    request_id = response.headers["X-Request-ID"]
    assert response.json() == {
        "detail": "Internal server error",
        "request_id": request_id,
    }
    assert "test-secret" not in response.text + caplog.text
    assert "Traceback" not in response.text + caplog.text
    record = caplog.records[-1]
    assert record.levelname == "ERROR"
    log = json.loads(record.getMessage())
    assert log["request_id"] == request_id
    assert log["error_class"] == "RuntimeError"
