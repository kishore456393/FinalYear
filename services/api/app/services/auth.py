from dataclasses import dataclass
from functools import cache
from secrets import token_urlsafe
from uuid import UUID

from anyio.to_thread import run_sync
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password, verify_password
from app.repositories.users import find_user_by_email


class InvalidCredentials(Exception):
    def __init__(self) -> None:
        super().__init__("Invalid sign-in credentials.")


@dataclass(frozen=True)
class ManagerIdentity:
    id: UUID
    org_id: UUID
    session_id: UUID | None = None


def normalize_email(email: str) -> str:
    return email.strip().lower()


@cache
def dummy_password_hash() -> str:
    return hash_password(token_urlsafe(32))


def check_unavailable_account(password: str) -> None:
    verify_password(password, dummy_password_hash())


async def authenticate_manager(
    session: AsyncSession, org_id: UUID, email: str, password: str
) -> ManagerIdentity:
    user = await find_user_by_email(session, org_id, normalize_email(email))
    if user is None or user.is_active is not True or user.role != "manager":
        await run_sync(check_unavailable_account, password)
        raise InvalidCredentials
    if not await run_sync(verify_password, password, user.password_hash):
        raise InvalidCredentials
    return ManagerIdentity(id=user.id, org_id=user.org_id)
