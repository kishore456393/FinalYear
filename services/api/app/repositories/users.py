from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import User


async def find_user_by_email(
    session: AsyncSession, org_id: UUID, email: str
) -> User | None:
    return await session.scalar(
        select(User).where(User.org_id == org_id, User.email == email)
    )
