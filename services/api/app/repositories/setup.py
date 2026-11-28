from uuid import UUID

from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import SetupState, User


async def setup_state(session: AsyncSession, *, lock: bool = False) -> SetupState:
    query = select(SetupState).where(SetupState.id == 1)
    if lock:
        query = query.with_for_update()
    return (await session.execute(query)).scalar_one()


async def has_users(session: AsyncSession) -> bool:
    return bool(await session.scalar(select(exists().where(User.id.is_not(None)))))


async def saved_org_id(session: AsyncSession) -> UUID | None:
    return (await setup_state(session)).org_id
