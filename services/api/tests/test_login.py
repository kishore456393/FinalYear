from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from http.cookies import SimpleCookie
from unittest.mock import AsyncMock
from uuid import UUID

import jwt
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.core.config import Settings
from app.core.security import hash_password
from app.main import create_app
from app.models import AuthSession, User

ORG_ID = UUID(int=1)
SIGNING_KEY = "test-only signing key " * 2
PASSWORD = "test-only login password"
ORIGIN = "http://localhost:3000"
HEADERS = {"Origin": ORIGIN, "X-CSRF-Protection": "1"}


@pytest.fixture
def login_api(
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[tuple[TestClient, AsyncMock]]:
    digest = hash_password(PASSWORD)
    accounts = {
        (ORG_ID, "manager@example.test"): User(
            id=UUID(int=2),
            org_id=ORG_ID,
            password_hash=digest,
            is_active=True,
            role="manager",
        ),
        (ORG_ID, "inactive@example.test"): User(
            id=UUID(int=3),
            org_id=ORG_ID,
            password_hash=digest,
            is_active=False,
            role="manager",
        ),
        (ORG_ID, "admin@example.test"): User(
            id=UUID(int=4),
            org_id=ORG_ID,
            password_hash=digest,
            is_active=True,
            role="admin",
        ),
        (UUID(int=5), "other-org@example.test"): User(
            id=UUID(int=6),
            org_id=UUID(int=5),
            password_hash=digest,
            is_active=True,
            role="manager",
        ),
    }
    find = AsyncMock(
        side_effect=lambda _session, org, email: accounts.get((org, email))
    )
    monkeypatch.setattr("app.services.auth.find_user_by_email", find)
    records: dict[tuple[UUID, UUID], AuthSession] = {}

    async def add(_database: object, record: AuthSession) -> None:
        records[record.org_id, record.id] = record

    async def lookup(
        _database: object, org_id: UUID, session_id: UUID, user_id: UUID, *, lock: bool
    ) -> tuple[AuthSession, User] | None:
        record = records.get((org_id, session_id))
        if record is not None and record.user_id == user_id:
            for (account_org, _), user in accounts.items():
                if account_org == org_id and user.id == user_id:
                    return record, user
        return None

    monkeypatch.setattr("app.services.sessions.add_session", add)
    monkeypatch.setattr("app.services.sessions.find_session", lookup)
    settings = Settings(
        database_url="postgresql+asyncpg://test@localhost/test",
        redis_url="redis://localhost/0",
        frontend_origin=ORIGIN,
        auth_org_id=ORG_ID,
        jwt_secret=SecretStr(SIGNING_KEY),
        cookie_secure=True,
        auth_access_ttl_min=10,
        auth_refresh_ttl_hours=8,
        auth_attempts_per_account=2,
        auth_attempts_per_ip=5,
    )
    with TestClient(create_app(settings), base_url="https://localhost") as client:
        yield client, find


def test_login_sets_only_two_signed_session_cookies(
    login_api: tuple[TestClient, AsyncMock], caplog: pytest.LogCaptureFixture
) -> None:
    client, find = login_api
    response = client.post(
        "/auth/login",
        headers=HEADERS,
        json={"email": " MANAGER@EXAMPLE.TEST ", "password": PASSWORD},
    )
    assert response.status_code == 204
    assert not response.content
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["access-control-allow-origin"] == ORIGIN
    assert find.await_args.args[1:] == (ORG_ID, "manager@example.test")

    cookies = SimpleCookie()
    for cookie in response.headers.get_list("set-cookie"):
        cookies.load(cookie)
    assert set(cookies) == {"access_token", "refresh_token"}
    claims_by_use = {}
    for token_use, path, lifetime in (
        ("access", "/", 600),
        ("refresh", "/auth", 28800),
    ):
        cookie = cookies[f"{token_use}_token"]
        assert cookie["httponly"] and cookie["secure"]
        assert cookie["samesite"] == "lax"
        assert cookie["path"] == path and not cookie["domain"]
        assert int(cookie["max-age"]) == lifetime
        claims = jwt.decode(
            cookie.value,
            SIGNING_KEY,
            algorithms=["HS256"],
            audience="workplace-manager",
            issuer="workplace-api",
        )
        assert claims["org_id"] == str(ORG_ID)
        assert claims["sub"] == str(UUID(int=2))
        assert claims["token_use"] == token_use
        assert claims["exp"] - claims["iat"] == lifetime
        assert cookie.value not in caplog.text
        claims_by_use[token_use] = claims
    assert claims_by_use["access"]["sid"] == claims_by_use["refresh"]["sid"]
    assert claims_by_use["access"]["jti"] != claims_by_use["refresh"]["jti"]
    assert PASSWORD not in caplog.text


@pytest.mark.parametrize(
    ("email", "password"),
    [
        ("manager@example.test", "test-only wrong password"),
        ("inactive@example.test", PASSWORD),
        ("admin@example.test", PASSWORD),
        ("other-org@example.test", PASSWORD),
        ("missing@example.test", PASSWORD),
    ],
)
def test_credentials_fail_with_generic_error(
    login_api: tuple[TestClient, AsyncMock],
    caplog: pytest.LogCaptureFixture,
    email: str,
    password: str,
) -> None:
    client, find = login_api
    response = client.post(
        "/auth/login", headers=HEADERS, json={"email": email, "password": password}
    )
    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid sign-in credentials."}
    assert "set-cookie" not in response.headers
    assert find.await_args.args[1] == ORG_ID
    assert password not in response.text + caplog.text


def test_login_rejects_forged_org_and_cross_site_requests(
    login_api: tuple[TestClient, AsyncMock],
    caplog: pytest.LogCaptureFixture,
) -> None:
    client, find = login_api
    body = {"email": "manager@example.test", "password": PASSWORD}
    response = client.post(
        "/auth/login", headers=HEADERS, json={**body, "org_id": str(UUID(int=5))}
    )
    assert response.status_code == 422
    assert response.json() == {"detail": "Invalid request."}
    assert PASSWORD not in response.text + caplog.text
    response = client.post(
        "/auth/login",
        headers={**HEADERS, "Origin": "https://other.example.test"},
        json=body,
    )
    assert response.status_code == 403
    assert "access-control-allow-origin" not in response.headers
    assert (
        client.post("/auth/login", headers={"Origin": ORIGIN}, json=body).status_code
        == 403
    )
    find.assert_not_awaited()


def test_account_limit_normalizes_email_before_counting(
    login_api: tuple[TestClient, AsyncMock], monkeypatch: pytest.MonkeyPatch
) -> None:
    client, find = login_api
    clock = 100.0
    monkeypatch.setattr("app.services.login.monotonic", lambda: clock)

    for email in [
        " MANAGER@EXAMPLE.TEST ",
        "manager@example.test",
        "manager@example.test",
    ]:
        response = client.post(
            "/auth/login",
            headers=HEADERS,
            json={"email": email, "password": "test-only wrong password"},
        )
    assert response.status_code == 429
    assert int(response.headers["retry-after"]) > 0
    assert find.await_count == 2

    clock += 60
    response = client.post(
        "/auth/login",
        headers=HEADERS,
        json={"email": "manager@example.test", "password": PASSWORD},
    )
    assert response.status_code == 204


def test_ip_limit_covers_different_accounts(
    login_api: tuple[TestClient, AsyncMock],
) -> None:
    client, find = login_api
    for index in range(5):
        response = client.post(
            "/auth/login",
            headers=HEADERS,
            json={"email": f"missing{index}@example.test", "password": PASSWORD},
        )
        assert response.status_code == 401
    response = client.post(
        "/auth/login",
        headers={**HEADERS, "X-Forwarded-For": "192.0.2.1"},
        json={"email": "manager@example.test", "password": PASSWORD},
    )
    assert response.status_code == 429
    assert find.await_count == 5


def sign_in(client: TestClient) -> None:
    response = client.post(
        "/auth/login",
        headers=HEADERS,
        json={"email": "manager@example.test", "password": PASSWORD},
    )
    assert response.status_code == 204


def test_refresh_works_without_access_cookie_and_reuse_revokes(
    login_api: tuple[TestClient, AsyncMock], caplog: pytest.LogCaptureFixture
) -> None:
    client, _ = login_api
    sign_in(client)
    old_refresh = client.cookies["refresh_token"]
    original = jwt.decode(
        old_refresh,
        SIGNING_KEY,
        algorithms=["HS256"],
        audience="workplace-manager",
    )
    client.cookies.delete("access_token")
    assert client.get("/auth/session").status_code == 401

    response = client.post("/auth/refresh", headers=HEADERS)
    assert response.status_code == 204 and not response.content
    new_refresh = client.cookies["refresh_token"]
    rotated = jwt.decode(
        new_refresh,
        SIGNING_KEY,
        algorithms=["HS256"],
        audience="workplace-manager",
    )
    assert original["jti"] != rotated["jti"]
    assert original["sid"] == rotated["sid"]
    assert original["exp"] == rotated["exp"]
    assert client.get("/auth/session").json() == {
        "user_id": str(UUID(int=2)),
        "org_id": str(ORG_ID),
        "role": "manager",
    }

    client.cookies.delete("refresh_token")
    reused = client.post(
        "/auth/refresh",
        headers={**HEADERS, "Cookie": f"refresh_token={old_refresh}"},
    )
    assert reused.status_code == 401
    assert reused.json() == {"detail": "Invalid session."}
    assert client.get("/auth/session").status_code == 401
    assert old_refresh not in caplog.text + reused.text
    assert new_refresh not in caplog.text + reused.text


def test_logout_requires_csrf_and_revokes_both_tokens(
    login_api: tuple[TestClient, AsyncMock],
) -> None:
    client, _ = login_api
    sign_in(client)
    access = client.cookies["access_token"]
    refresh = client.cookies["refresh_token"]
    assert client.post("/auth/logout", headers={"Origin": ORIGIN}).status_code == 403
    assert (
        client.post(
            "/auth/refresh",
            headers={**HEADERS, "Origin": "https://other.example.test"},
        ).status_code
        == 403
    )
    assert client.get("/auth/session").status_code == 200

    response = client.post("/auth/logout", headers=HEADERS)
    assert response.status_code == 204 and not response.content
    bars = SimpleCookie()
    for cookie in response.headers.get_list("set-cookie"):
        bars.load(cookie)
    assert bars["access_token"]["path"] == "/"
    assert bars["refresh_token"]["path"] == "/auth"
    assert all(cookie["max-age"] == "0" for cookie in bars.values())
    revoked_access = client.get(
        "/auth/session", headers={"Cookie": f"access_token={access}"}
    )
    assert revoked_access.status_code == 401
    revoked_refresh = client.post(
        "/auth/refresh", headers={**HEADERS, "Cookie": f"refresh_token={refresh}"}
    )
    assert revoked_refresh.status_code == 401


@pytest.mark.parametrize("field", ["exp", "org_id", "token_use", "sub"])
def test_invalid_access_claims_are_rejected(
    login_api: tuple[TestClient, AsyncMock],
    field: str,
) -> None:
    client, _ = login_api
    sign_in(client)
    token = client.cookies["access_token"]
    claims = jwt.decode(
        token,
        SIGNING_KEY,
        algorithms=["HS256"],
        audience="workplace-manager",
    )
    claims[field] = {
        "exp": datetime.now(UTC) - timedelta(minutes=1),
        "org_id": str(UUID(int=5)),
        "token_use": "refresh",
        "sub": str(UUID(int=6)),
    }[field]
    invalid = jwt.encode(claims, SIGNING_KEY, algorithm="HS256")
    response = client.get(
        "/auth/session", headers={"Cookie": f"access_token={invalid}"}
    )
    assert response.status_code == 401


def test_role_and_active_status_are_checked_on_every_request(
    login_api: tuple[TestClient, AsyncMock],
) -> None:
    client, find = login_api
    sign_in(client)
    manager = find.side_effect(None, ORG_ID, "manager@example.test")
    manager.role = "admin"
    assert client.get("/auth/session").status_code == 403
    manager.role = "manager"
    manager.is_active = False
    assert client.get("/auth/session").status_code == 401
    assert client.post("/auth/refresh", headers=HEADERS).status_code == 401
