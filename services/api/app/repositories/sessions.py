from uuid import UUID

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AuthSession, User


async def add_session(database: AsyncSession, record: AuthSession) -> None:
    database.add(record)
    await database.flush()


async def find_session(
    database: AsyncSession, org_id: UUID, session_id: UUID, user_id: UUID, *, lock: bool
) -> tuple[AuthSession, User] | None:
    query = (
        select(AuthSession, User)
        .join(
            User,
            and_(User.org_id == AuthSession.org_id, User.id == AuthSession.user_id),
        )
        .where(
            AuthSession.org_id == org_id,
            AuthSession.id == session_id,
            AuthSession.user_id == user_id,
        )
    )
    if lock:
        query = query.with_for_update(of=AuthSession)
    row = (await database.execute(query)).one_or_none()
    return (row[0], row[1]) if row else None
