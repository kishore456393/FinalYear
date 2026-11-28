from hmac import compare_digest
from uuid import uuid4

from anyio.to_thread import run_sync
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.security import hash_password
from app.models import Organization, User
from app.repositories.setup import has_users, setup_state
from app.services.auth import normalize_email

WEAK_PASSWORDS = frozenset(
    {
        "passwordpassword",
        "password123456",
        "password123456789",
        "123456789012345",
        "12345678901234567890",
        "qwertyuiopasdfgh",
        "letmeinletmeinletmein",
        "adminadminadmin",
        "iloveyouiloveyou",
    }
)


class SetupClosed(Exception):
    pass


class SetupRejected(Exception):
    pass


class SetupService:
    def __init__(self, settings: Settings, sessions: async_sessionmaker[AsyncSession]):
        self.settings = settings
        self.sessions = sessions

    async def available(self) -> bool:
        if self.settings.setup_token is None or self.settings.jwt_secret is None:
            return False
        if len(self.settings.jwt_secret.get_secret_value().encode()) < 32:
            return False
        async with self.sessions() as session:
            state = await setup_state(session)
            return not state.completed and not await has_users(session)

    async def create(self, token: str, email: str, password: str) -> None:
        if not await self.available():
            raise SetupClosed
        configured = self.settings.setup_token
        if configured is None or not compare_digest(
            token.encode(), configured.get_secret_value().encode()
        ):
            raise SetupRejected
        email = normalize_email(email)
        local, separator, domain = email.partition("@")
        if (
            not local
            or not separator
            or not domain
            or "@" in domain
            or any(c.isspace() for c in email)
        ):
            raise SetupRejected
        if len(password) < 15 or password.casefold() in WEAK_PASSWORDS:
            raise SetupRejected
        password_hash = await run_sync(hash_password, password)
        async with self.sessions.begin() as session:
            state = await setup_state(session, lock=True)
            if state.completed or await has_users(session):
                raise SetupClosed
            org_id = self.settings.auth_org_id or uuid4()
            if await session.get(Organization, org_id) is None:
                session.add(Organization(id=org_id, name="Demo Org"))
                await session.flush()
            session.add(
                User(
                    id=uuid4(),
                    org_id=org_id,
                    email=email,
                    password_hash=password_hash,
                    role="manager",
                )
            )
            state.org_id = org_id
            state.completed = True
