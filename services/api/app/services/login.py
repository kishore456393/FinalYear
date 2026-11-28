from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from math import ceil
from time import monotonic
from uuid import uuid4

import jwt
from anyio import CapacityLimiter, WouldBlock
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.services.auth import authenticate_manager, normalize_email


class LoginLimited(Exception):
    def __init__(self, retry_after: int) -> None:
        self.retry_after = retry_after
        super().__init__("Too many sign-in attempts.")


@dataclass(frozen=True, repr=False)
class LoginTokens:
    access: str
    refresh: str


class LoginService:
    def __init__(
        self, settings: Settings, sessions: async_sessionmaker[AsyncSession]
    ) -> None:
        self.settings = settings
        self.sessions = sessions
        self.capacity = CapacityLimiter(settings.auth_max_concurrent_checks)
        self.window_end = 0.0
        self.attempts = 0
        self.accounts: dict[str, int] = {}
        self.addresses: dict[str, int] = {}

    def count_attempt(self, email: str, address: str) -> None:
        now = monotonic()
        if now >= self.window_end:
            self.window_end = now + self.settings.auth_window_seconds
            self.attempts = 0
            self.accounts.clear()
            self.addresses.clear()
        by_account = self.accounts.get(email, 0)
        by_address = self.addresses.get(address, 0)
        if (
            by_account >= self.settings.auth_attempts_per_account
            or by_address >= self.settings.auth_attempts_per_ip
            or self.attempts >= self.settings.auth_attempts_total
        ):
            raise LoginLimited(max(1, ceil(self.window_end - now)))
        self.accounts[email] = by_account + 1
        self.addresses[address] = by_address + 1
        self.attempts += 1

    async def login(self, email: str, password: str, address: str) -> LoginTokens:
        org_id = self.settings.auth_org_id
        secret = self.settings.jwt_secret
        if org_id is None or secret is None:
            raise RuntimeError("Login is not configured.")

        self.count_attempt(normalize_email(email), address)
        try:
            self.capacity.acquire_nowait()
        except WouldBlock:
            raise LoginLimited(1) from None
        try:
            async with self.sessions() as session:
                manager = await authenticate_manager(session, org_id, email, password)
        finally:
            self.capacity.release()

        now = datetime.now(UTC)
        claims = {
            "sub": str(manager.id),
            "org_id": str(manager.org_id),
            "sid": str(uuid4()),
            "iat": now,
            "iss": "workplace-api",
            "aud": "workplace-manager",
        }
        key = secret.get_secret_value()
        access = jwt.encode(
            {
                **claims,
                "token_use": "access",
                "jti": str(uuid4()),
                "exp": now + timedelta(minutes=self.settings.auth_access_ttl_min),
            },
            key,
            algorithm="HS256",
        )
        refresh = jwt.encode(
            {
                **claims,
                "token_use": "refresh",
                "jti": str(uuid4()),
                "exp": now + timedelta(hours=self.settings.auth_refresh_ttl_hours),
            },
            key,
            algorithm="HS256",
        )
        return LoginTokens(access=access, refresh=refresh)
