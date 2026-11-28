from asyncio import to_thread
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import verify_password
from app.repositories.users import find_user_by_email


class InvalidCredentials(Exception):
    def __init__(self) -> None:
        super().__init__("Invalid sign-in credentials.")


@dataclass(frozen=True)
class ManagerIdentity:
    id: UUID
    org_id: UUID


def normalize_email(email: str) -> str:
    return email.strip().lower()


async def authenticate_manager(
    session: AsyncSession, org_id: UUID, email: str, password: str
) -> ManagerIdentity:
    user = await find_user_by_email(session, org_id, normalize_email(email))
    if user is None or user.is_active is not True or user.role != "manager":
        raise InvalidCredentials
    if not await to_thread(verify_password, password, user.password_hash):
        raise InvalidCredentials
    return ManagerIdentity(id=user.id, org_id=user.org_id)
