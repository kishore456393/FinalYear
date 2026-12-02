from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from hmac import compare_digest
from uuid import UUID, uuid4

import jwt
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.models import AuthSession
from app.repositories.sessions import add_session, find_session
from app.services.auth import ManagerIdentity

ISSUER = "workplace-api"
AUDIENCE = "workplace-manager"
ALGORITHM = "HS256"


class InvalidSession(Exception):
    pass


class WrongRole(Exception):
    pass


@dataclass(frozen=True, repr=False)
class SessionTokens:
    access: str
    refresh: str
    access_max_age: int
    refresh_max_age: int


@dataclass(frozen=True)
class TokenIdentity:
    org_id: UUID
    user_id: UUID
    session_id: UUID
    token_id: UUID


def refresh_digest(token_id: UUID) -> bytes:
    return sha256(token_id.bytes).digest()


class SessionService:
    def __init__(
        self, settings: Settings, sessions: async_sessionmaker[AsyncSession]
    ) -> None:
        if settings.auth_org_id is None or settings.jwt_secret is None:
            raise ValueError("Session service requires authentication settings.")
        self.settings = settings
        self.sessions = sessions
        self.org_id = settings.auth_org_id
        self.key = settings.jwt_secret

    def decode(self, token: str | None, use: str) -> TokenIdentity:
        if not token or len(token) > 4096:
            raise InvalidSession
        try:
            claims = jwt.decode(
                token,
                self.key.get_secret_value(),
                algorithms=[ALGORITHM],
                audience=AUDIENCE,
                issuer=ISSUER,
                options={
                    "require": [
                        "exp",
                        "iat",
                        "sub",
                        "org_id",
                        "sid",
                        "jti",
                        "token_use",
                    ],
                    "strict_aud": True,
                },
            )
            identity = TokenIdentity(
                org_id=UUID(str(claims["org_id"])),
                user_id=UUID(str(claims["sub"])),
                session_id=UUID(str(claims["sid"])),
                token_id=UUID(str(claims["jti"])),
            )
        except (jwt.InvalidTokenError, ValueError, TypeError):
            raise InvalidSession from None
        if claims["token_use"] != use or identity.org_id != self.org_id:
            raise InvalidSession
        return identity

    def issue(
        self, record: AuthSession, refresh_id: UUID, now: datetime
    ) -> SessionTokens:
        access_end = min(
            record.expires_at,
            now + timedelta(minutes=self.settings.auth_access_ttl_min),
        )
        claims = {
            "iss": ISSUER,
            "aud": AUDIENCE,
            "sub": str(record.user_id),
            "org_id": str(record.org_id),
            "sid": str(record.id),
            "iat": now,
        }
        key = self.key.get_secret_value()
        return SessionTokens(
            access=jwt.encode(
                {
                    **claims,
                    "jti": str(uuid4()),
                    "exp": access_end,
                    "token_use": "access",
                },
                key,
                algorithm=ALGORITHM,
            ),
            refresh=jwt.encode(
                {
                    **claims,
                    "jti": str(refresh_id),
                    "exp": record.expires_at,
                    "token_use": "refresh",
                },
                key,
                algorithm=ALGORITHM,
            ),
            access_max_age=int(access_end.timestamp()) - int(now.timestamp()),
            refresh_max_age=int(record.expires_at.timestamp()) - int(now.timestamp()),
        )

    async def start(
        self, database: AsyncSession, manager: ManagerIdentity
    ) -> SessionTokens:
        now = datetime.now(UTC).replace(microsecond=0)
        refresh_id = uuid4()
        record = AuthSession(
            org_id=manager.org_id,
            id=uuid4(),
            user_id=manager.id,
            refresh_digest=refresh_digest(refresh_id),
            expires_at=now + timedelta(hours=self.settings.auth_refresh_ttl_hours),
        )
        await add_session(database, record)
        return self.issue(record, refresh_id, now)

    async def lookup(
        self, database: AsyncSession, identity: TokenIdentity, *, lock: bool
    ) -> tuple[AuthSession, str, datetime]:
        match = await find_session(
            database, identity.org_id, identity.session_id, identity.user_id, lock=lock
        )
        if match is None:
            raise InvalidSession
        record, user = match
        now = datetime.now(UTC)
        if (
            record.revoked_at is not None
            or record.expires_at <= now
            or user.is_active is not True
        ):
            raise InvalidSession
        return record, user.role, now

    async def access(self, token: str | None, required_role: str) -> ManagerIdentity:
        identity = self.decode(token, "access")
        async with self.sessions() as database:
            _, role, _ = await self.lookup(database, identity, lock=False)
        if role != required_role:
            raise WrongRole
        return ManagerIdentity(
            id=identity.user_id, org_id=identity.org_id, session_id=identity.session_id
        )

    async def rotate(self, token: str | None) -> SessionTokens:
        identity = self.decode(token, "refresh")
        tokens = None
        async with self.sessions.begin() as database:
            record, role, now = await self.lookup(database, identity, lock=True)
            if role != "manager":
                raise InvalidSession
            if compare_digest(record.refresh_digest, refresh_digest(identity.token_id)):
                refresh_id = uuid4()
                record.refresh_digest = refresh_digest(refresh_id)
                tokens = self.issue(record, refresh_id, now)
            else:
                record.revoked_at = now
        # Exit the transaction before rejecting reuse so revocation is committed.
        if tokens is None:
            raise InvalidSession
        return tokens

    async def logout(self, token: str | None) -> None:
        identity = self.decode(token, "access")
        async with self.sessions.begin() as database:
            record, role, now = await self.lookup(database, identity, lock=True)
            if role != "manager":
                raise WrongRole
            record.revoked_at = now
