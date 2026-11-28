from math import ceil
from time import monotonic

from anyio import CapacityLimiter, WouldBlock

from app.core.config import Settings
from app.services.auth import authenticate_manager, normalize_email
from app.services.sessions import SessionService, SessionTokens


class LoginLimited(Exception):
    def __init__(self, retry_after: int) -> None:
        self.retry_after = retry_after
        super().__init__("Too many sign-in attempts.")


class AuthRateLimit:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.window_end = 0.0
        self.attempts = 0
        self.accounts: dict[str, int] = {}
        self.addresses: dict[str, int] = {}

    def count_attempt(self, address: str, email: str | None = None) -> None:
        now = monotonic()
        if now >= self.window_end:
            self.window_end = now + self.settings.auth_window_seconds
            self.attempts = 0
            self.accounts.clear()
            self.addresses.clear()
        by_account = self.accounts.get(email, 0) if email is not None else 0
        by_address = self.addresses.get(address, 0)
        if (
            by_account >= self.settings.auth_attempts_per_account
            or by_address >= self.settings.auth_attempts_per_ip
            or self.attempts >= self.settings.auth_attempts_total
        ):
            raise LoginLimited(max(1, ceil(self.window_end - now)))
        if email is not None:
            self.accounts[email] = by_account + 1
        self.addresses[address] = by_address + 1
        self.attempts += 1


class LoginService:
    def __init__(self, settings: Settings, sessions: SessionService) -> None:
        self.settings = settings
        self.sessions = sessions
        self.capacity = CapacityLimiter(settings.auth_max_concurrent_checks)
        self.rate = AuthRateLimit(settings)

    async def login(self, email: str, password: str, address: str) -> SessionTokens:
        self.rate.count_attempt(address, normalize_email(email))
        try:
            self.capacity.acquire_nowait()
        except WouldBlock:
            raise LoginLimited(1) from None
        try:
            async with self.sessions.sessions.begin() as database:
                manager = await authenticate_manager(
                    database, self.sessions.org_id, email, password
                )
                return await self.sessions.start(database, manager)
        finally:
            self.capacity.release()
