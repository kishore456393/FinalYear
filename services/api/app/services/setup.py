import logging
from hmac import compare_digest
from re import sub
from uuid import uuid4

from anyio.to_thread import run_sync
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.password_policy import is_acceptable_password
from app.core.security import hash_password
from app.models import Organization, User
from app.repositories.setup import has_users, setup_state
from app.services.auth import normalize_email

logger = logging.getLogger(__name__)


def is_strong_setup_token(token: str) -> bool:
    normalized = sub(r"[^a-z0-9]", "", token.casefold())
    return (
        len(token) >= 32
        and len(normalized) >= 2
        and len(set(normalized)) >= 2
        and not any(
            marker in normalized
            for marker in (
                "changeme",
                "replaceme",
                "placeholder",
                "generatealongrandomstring",
            )
        )
        and not normalized.startswith(("example", "sampletoken", "yoursetuptoken"))
    )


class SetupClosed(Exception):
    pass


class SetupRejected(Exception):
    pass


class SetupService:
    def __init__(self, settings: Settings, sessions: async_sessionmaker[AsyncSession]):
        self.settings = settings
        self.sessions = sessions
        self.weak_token_reported = False

    async def available(self) -> bool:
        if self.settings.setup_token is None or self.settings.jwt_secret is None:
            return False
        if len(self.settings.jwt_secret.get_secret_value().encode()) < 32:
            return False
        async with self.sessions() as session:
            state = await setup_state(session)
            if state.completed or await has_users(session):
                return False
        if is_strong_setup_token(self.settings.setup_token.get_secret_value()):
            return True
        if not self.weak_token_reported:
            logger.warning(
                "SETUP_TOKEN must be at least 32 characters and use a generated random value. "
                "First-run setup is unavailable."
            )
            self.weak_token_reported = True
        return False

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
        if not is_acceptable_password(password):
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
